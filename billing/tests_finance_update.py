from datetime import date
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company
from crm.models import CRMEntity
from operations.models import OperationalSite, ServiceContract
from security_crm.models import (
    ClientLocation,
    SecurityProposal,
    ProposalVersion,
    ProposalServiceLine,
    SecurityServiceType,
)
from security_crm.services.location_revisions import get_date_range_segments
from billing.models import (
    ClientInvoice,
    ClientInvoiceStatus,
    ClientBillingConfiguration,
)
from finance.models import (
    SecurityFinanceConfiguration,
    BankAccount,
    ChartOfAccount,
    AccountType,
    ClientWithholdingCertificate,
    SalesTaxSplitRecord,
)
from finance.services.posting_service import AccountingPostingService
from finance.services.executive_dashboard_service import ExecutiveFinanceDashboardService
from finance.services.period_service import ensure_open_period_and_foundation


class SecurityFinanceUpdateTestSuite(TransactionTestCase):
    def setUp(self):
        self._schema_patcher = patch(
            "finance.services.salary_sheet_service.ensure_payroll_schema_synced",
            return_value=None,
        )
        self._schema_patcher.start()
        self.addCleanup(self._schema_patcher.stop)

        self.company = Company.objects.create(name="One Security Test Co")
        self.user = User.objects.create_user(
            username="fin_tester",
            password="Password123!",
            company=self.company,
            role="admin",
            is_superuser=True,
        )
        ensure_open_period_and_foundation(self.company, date(2026, 11, 10))
        ensure_open_period_and_foundation(self.company, date(2026, 11, 15))
        ensure_open_period_and_foundation(self.company, date.today())

        self.client_api = APIClient()
        self.client_api.force_authenticate(user=self.user)
        self.client_api.credentials(HTTP_X_COMPANY_ID=str(self.company.id))

        self.fin_cfg, _ = SecurityFinanceConfiguration.objects.get_or_create(
            company=self.company, is_active=True
        )
        coa_bank = ChartOfAccount.objects.filter(
            company=self.company, account_code="1120", is_active=True
        ).first() or ChartOfAccount.objects.filter(
            company=self.company, account_type=AccountType.ASSET, allow_posting=True, is_active=True
        ).first()
        self.bank = BankAccount.objects.create(
            company=self.company,
            account_type="BANK",
            bank_name="HBL",
            account_title="Operating Main",
            account_number="0011223344",
            chart_of_account=coa_bank,
            is_active=True,
        )

        self.crm_client = CRMEntity.objects.create(
            company=self.company, entity_type="CLIENT", name="Denning Group", active=True
        )
        self.site_a = OperationalSite.objects.create(
            company=self.company, crm_entity=self.crm_client, name="Denning Korangi", address="Korangi Rd", is_active=True
        )
        self.site_b = OperationalSite.objects.create(
            company=self.company, crm_entity=self.crm_client, name="Denning Seaview", address="Seaview Rd", is_active=True
        )
        self.contract = ServiceContract.objects.create(
            company=self.company,
            crm_entity=self.crm_client,
            contract_code="CNT-DEN-001",
            start_date=date(2026, 1, 1),
            status="ACTIVE",
        )
        self.contract.sites.add(self.site_a, self.site_b)

        self.loc_a = ClientLocation.objects.create(
            company=self.company, customer=self.crm_client, name="Denning Korangi", food_allowance=Decimal("3000.00"), is_active=True
        )
        self.loc_b = ClientLocation.objects.create(
            company=self.company, customer=self.crm_client, name="Denning Seaview", food_allowance=Decimal("5000.00"), is_active=True
        )

        self.svc_type = SecurityServiceType.objects.create(
            company=self.company, code="GD-CIV", name="Security Guard (Civil)"
        )
        self.proposal = SecurityProposal.objects.create(
            company=self.company, customer=self.crm_client, title="Denning Proposal", status="ACTIVE"
        )
        self.prop_ver = ProposalVersion.objects.create(
            company=self.company,
            proposal=self.proposal,
            version_number=1,
            service_charges_per_guard=Decimal("3000.00"),
            tax_rate=Decimal("8.00"),
            sales_tax_basis="TOTAL_SALE",
            withholding_tax_rate=Decimal("7.00"),
            withholding_tax_basis="INVOICE_AMOUNT",
        )
        self.proposal.approved_version = self.prop_ver
        self.proposal.save()

        ProposalServiceLine.objects.create(
            company=self.company,
            proposal_version=self.prop_ver,
            location=self.loc_a,
            service_type=self.svc_type,
            quantity=1,
            client_rate=Decimal("44000.00"),
            guard_salary=Decimal("35000.00"),
            billing_unit="MONTHLY",
        )
        ProposalServiceLine.objects.create(
            company=self.company,
            proposal_version=self.prop_ver,
            location=self.loc_b,
            service_type=self.svc_type,
            quantity=2,
            client_rate=Decimal("50000.00"),
            guard_salary=Decimal("37000.00"),
            billing_unit="MONTHLY",
        )

    def test_configurable_sales_tax_split_validation(self):
        self.fin_cfg.client_sales_tax_share_pct = Decimal("30.00")
        self.fin_cfg.company_sales_tax_share_pct = Decimal("70.00")
        self.fin_cfg.clean()

        self.fin_cfg.client_sales_tax_share_pct = Decimal("20.00")
        self.fin_cfg.company_sales_tax_share_pct = Decimal("70.00")
        with self.assertRaises(ValidationError):
            self.fin_cfg.clean()

    def test_client_billing_config_and_custom_location_groups(self):
        resp = self.client_api.post(
            "/api/billing/client-billing-configs/save-client-config/",
            {
                "client_id": str(self.crm_client.id),
                "billing_method": "ATTENDANCE_RATE",
                "invoice_mode": "CHEQUE",
                "grouping_mode": "CUSTOM_GROUPS",
                "payment_terms_days": 45,
                "location_groups": [
                    {"group_name": "South Group", "site_ids": [str(self.site_a.id)]},
                    {"group_name": "Beach Group", "site_ids": [str(self.site_b.id)]},
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        cfg = ClientBillingConfiguration.objects.get(company=self.company, client=self.crm_client)
        self.assertEqual(cfg.billing_method, "ATTENDANCE_RATE")
        self.assertEqual(cfg.location_groups.filter(is_deleted=False).count(), 2)

        # Duplicate site across two groups must fail cleanly
        dup_resp = self.client_api.post(
            "/api/billing/client-billing-configs/save-client-config/",
            {
                "client_id": str(self.crm_client.id),
                "billing_method": "ATTENDANCE_RATE",
                "invoice_mode": "CHEQUE",
                "grouping_mode": "CUSTOM_GROUPS",
                "location_groups": [
                    {"group_name": "G1", "site_ids": [str(self.site_a.id)]},
                    {"group_name": "G2", "site_ids": [str(self.site_a.id)]},
                ],
            },
            format="json",
        )
        self.assertEqual(dup_resp.status_code, 400)

    def test_attendance_custom_date_range_option_a_segments(self):
        segs = get_date_range_segments(self.loc_a, date(2026, 10, 26), date(2026, 11, 26), prop_ver=self.prop_ver)
        self.assertEqual(len(segs), 2)
        self.assertEqual(segs[0]["days"], 6)
        self.assertEqual(segs[0]["days_in_month"], 31)
        self.assertEqual(segs[1]["days"], 26)
        self.assertEqual(segs[1]["days_in_month"], 30)

        resp = self.client_api.get(
            "/api/billing/client-invoices/crm-billing-preview/?start_date=2026-10-26&end_date=2026-11-26"
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["period_start"], "2026-10-26")
        self.assertEqual(resp.data["period_end"], "2026-11-26")

    def test_cheque_and_cash_invoice_generation_snapshots(self):
        # Cheque site A: Base 44,000 + SC 3,000 + Food 3,000 = 50,000; ST 8% of 44,000 = 3,520; Total = 53,520; WHT 7% = 3,746.40
        # Cash site B: Base 100,000 + Food 10,000 = 110,000; SC = 0, ST = 0, WHT = 0
        resp = self.client_api.post(
            "/api/billing/client-invoices/generate-configured-invoices/",
            {
                "billing_month": "2026-11",
                "batches": [
                    {
                        "client_id": str(self.crm_client.id),
                        "billing_month": "2026-11",
                        "billing_method": "CONTRACT_RATE",
                        "invoice_mode": "CHEQUE",
                        "grouping_mode": "PER_LOCATION",
                        "site_ids": [str(self.site_a.id)],
                        "initial_status": "ISSUED",
                    },
                    {
                        "client_id": str(self.crm_client.id),
                        "billing_month": "2026-11",
                        "billing_method": "CONTRACT_RATE",
                        "invoice_mode": "CASH",
                        "grouping_mode": "PER_LOCATION",
                        "site_ids": [str(self.site_b.id)],
                        "initial_status": "ISSUED",
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        invs = {i["invoice_mode"]: i for i in resp.data["invoices"]}
        chq = invs["CHEQUE"]
        csh = invs["CASH"]

        self.assertEqual(Decimal(chq["subtotal"]), Decimal("50000.00"))
        self.assertEqual(Decimal(chq["tax_amount"]), Decimal("3520.00"))
        self.assertEqual(Decimal(chq["grand_total"]), Decimal("53520.00"))
        self.assertEqual(Decimal(chq["crm_wht_amount"]), Decimal("3746.40"))
        self.assertEqual(Decimal(chq["client_st_amount"]), Decimal("704.00"))
        self.assertEqual(Decimal(chq["company_st_amount"]), Decimal("2816.00"))

        self.assertEqual(Decimal(csh["service_charges_amount"]), Decimal("0.00"))
        self.assertEqual(Decimal(csh["tax_amount"]), Decimal("0.00"))
        self.assertEqual(Decimal(csh["crm_wht_amount"]), Decimal("0.00"))
        self.assertEqual(Decimal(csh["grand_total"]), Decimal("110000.00"))

    def test_recovery_tax_split_wht_locks_gl_and_net_revenue(self):
        inv = ClientInvoice.objects.create(
            company=self.company,
            invoice_number="INV-TEST-100K",
            client=self.crm_client,
            contract=self.contract,
            billing_month="2026-11",
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            invoice_date=date(2026, 11, 5),
            due_date=date(2026, 12, 5),
            subtotal=Decimal("100000.00"),
            tax_amount=Decimal("8000.00"),
            grand_total=Decimal("108000.00"),
            invoice_mode="CHEQUE",
            billing_method="CONTRACT_RATE",
            base_service_amount=Decimal("90000.00"),
            service_charges_amount=Decimal("5000.00"),
            food_allowance_amount=Decimal("5000.00"),
            crm_wht_rate=Decimal("7.00"),
            crm_wht_basis="INVOICE_AMOUNT",
            crm_wht_amount=Decimal("7560.00"),
            client_st_share_pct=Decimal("20.00"),
            company_st_share_pct=Decimal("80.00"),
            client_st_amount=Decimal("1600.00"),
            company_st_amount=Decimal("6400.00"),
            status=ClientInvoiceStatus.ISSUED,
        )

        # Partial payment 1: Cash 50,000 + WHT ON (7,560) + Client ST ON (1,600)
        p1 = self.client_api.post(
            f"/api/billing/client-invoices/{inv.id}/record-payment/",
            {
                "amount": "50000.00",
                "payment_method": "BANK_TRANSFER",
                "bank_account_id": str(self.bank.id),
                "receipt_date": "2026-11-10",
                "wht_deducted": True,
                "client_st_deposited": True,
                "client_st_challan_no": "CST-881",
            },
            format="json",
        )
        self.assertEqual(p1.status_code, 200, p1.data)
        inv.refresh_from_db()
        self.assertEqual(inv.status, ClientInvoiceStatus.PARTIALLY_PAID)
        self.assertEqual(inv.withheld_amount, Decimal("7560.00"))
        self.assertEqual(inv.client_st_settled_amount, Decimal("1600.00"))
        self.assertEqual(inv.outstanding_amount, Decimal("48840.00"))

        wht_cert = ClientWithholdingCertificate.objects.get(company=self.company, client_invoice=inv)
        self.assertEqual(wht_cert.payment_status, "PENDING")
        self.assertEqual(wht_cert.challan_status, "PENDING_CHALLAN")

        st_client = SalesTaxSplitRecord.objects.get(company=self.company, invoice=inv, portion_type="CLIENT")
        self.assertEqual(st_client.payment_status, "PAID")
        self.assertEqual(st_client.challan_status, "PENDING_CHALLAN")

        st_company = SalesTaxSplitRecord.objects.get(company=self.company, invoice=inv, portion_type="COMPANY")
        self.assertEqual(st_company.payment_status, "PENDING")
        self.assertEqual(st_company.tax_amount, Decimal("6400.00"))

        # Partial payment 2 trying duplicate WHT deduction must fail
        p2_bad = self.client_api.post(
            f"/api/billing/client-invoices/{inv.id}/record-payment/",
            {
                "amount": "48840.00",
                "wht_deducted": True,
            },
            format="json",
        )
        self.assertEqual(p2_bad.status_code, 400)

        # Partial payment 2 clean settlement of remaining 48,840
        p2_ok = self.client_api.post(
            f"/api/billing/client-invoices/{inv.id}/record-payment/",
            {
                "amount": "48840.00",
                "payment_method": "BANK_TRANSFER",
                "bank_account_id": str(self.bank.id),
                "receipt_date": "2026-11-15",
                "wht_deducted": False,
                "client_st_deposited": False,
            },
            format="json",
        )
        self.assertEqual(p2_ok.status_code, 200, p2_ok.data)
        inv.refresh_from_db()
        self.assertEqual(inv.status, ClientInvoiceStatus.PAID)
        self.assertEqual(inv.outstanding_amount, Decimal("0.00"))
        self.assertEqual(SalesTaxSplitRecord.objects.filter(company=self.company, invoice=inv, portion_type="COMPANY").count(), 1)

        # GL Balanced Posting check & Dashboard Net Company Revenue check
        je_inv = AccountingPostingService.post_client_invoice(inv, user=self.user)
        self.assertEqual(je_inv.total_debit, je_inv.total_credit)
        for rcpt in inv.client.client_receipts.filter(company=self.company):
            je_r = AccountingPostingService.post_client_receipt(rcpt, user=self.user)
            self.assertEqual(je_r.total_debit, je_r.total_credit)

        kpis = ExecutiveFinanceDashboardService.get_executive_dashboard(
            self.company, start_date=date(2026, 11, 1), end_date=date(2026, 11, 30)
        )["kpis"]
        self.assertEqual(kpis["gross_billing_revenue"], Decimal("100000.0000"))
        self.assertEqual(kpis["wht_deducted_period"], Decimal("7560.0000"))
        self.assertEqual(kpis["revenue_this_period"], Decimal("92440.0000"))

        # Challan confirmation & Company ST deposit endpoints
        c1 = self.client_api.post(
            f"/api/finance/client-withholding-certificates/{wht_cert.id}/confirm-paid/",
            {"cpr_challan_no": "CPR-WHT-01", "bank_name": "NBP"},
            format="json",
        )
        self.assertEqual(c1.status_code, 200, c1.data)
        self.assertEqual(c1.data["payment_status"], "PAID")
        self.assertEqual(c1.data["challan_status"], "CHALLAN_RECEIVED")

        c2 = self.client_api.post(
            f"/api/finance/sales-tax-splits/{st_client.id}/confirm-client-challan/",
            {"challan_number": "CST-881-VERIFIED"},
            format="json",
        )
        self.assertEqual(c2.status_code, 200, c2.data)
        self.assertEqual(c2.data["challan_status"], "CHALLAN_RECEIVED")

        c3 = self.client_api.post(
            f"/api/finance/sales-tax-splits/{st_company.id}/pay-company-st/",
            {"challan_number": "PSID-CO-80", "treasury_account_id": str(self.bank.id), "deduct_treasury": True},
            format="json",
        )
        self.assertEqual(c3.status_code, 200, c3.data)
        self.assertEqual(c3.data["payment_status"], "PAID")
        self.assertEqual(c3.data["challan_status"], "CHALLAN_RECEIVED")

    def test_crm_wht_auto_hydration_and_full_st_removal(self):
        """
        Verifies:
        1) An existing Cheque invoice created with crm_wht_amount=0 automatically hydrates
           WHT from CRM Fast Costing Grid upon API retrieval / auto-sync / payment.
        2) Checking BOTH 20% Client ST and 80% Company ST in Recovery removes 100% of Sales Tax
           from invoice Remaining Balance / Outstanding Amount cleanly.
        """
        legacy_inv = ClientInvoice.objects.create(
            company=self.company,
            client=self.crm_client,
            contract=self.contract,
            billing_month="2026-11",
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            invoice_date=date(2026, 11, 10),
            due_date=date(2026, 11, 25),
            subtotal=Decimal("100000.00"),
            tax_amount=Decimal("8000.00"),
            grand_total=Decimal("108000.00"),
            paid_amount=Decimal("0.00"),
            invoice_mode="CHEQUE",
            crm_wht_rate=Decimal("0.00"),
            crm_wht_amount=Decimal("0.00"),
            status=ClientInvoiceStatus.ISSUED,
            notes=f"Security Services - {self.site_a.name} (2026-11) [MODE:CONTRACT_RATE] [SITE:{self.site_a.id}] [FMT:CHEQUE]",
        )

        # Fetch invoice via API -> should hydrate CRM WHT (7% of 108,000 = 7,560) and 20/80 ST split
        r_get = self.client_api.get(f"/api/billing/client-invoices/{legacy_inv.id}/")
        self.assertEqual(r_get.status_code, 200, r_get.data)
        legacy_inv.refresh_from_db()
        self.assertEqual(legacy_inv.crm_wht_rate, Decimal("7.00"))
        self.assertEqual(legacy_inv.crm_wht_amount, Decimal("7560.00"))
        self.assertEqual(legacy_inv.client_st_amount, Decimal("1600.00"))
        self.assertEqual(legacy_inv.company_st_amount, Decimal("6400.00"))

        # Record Cash 92,440 + WHT 7,560 + Client 20% ST (1,600) + Company 80% ST (6,400) => Remaining = 0.00
        p_full = self.client_api.post(
            f"/api/billing/client-invoices/{legacy_inv.id}/record-payment/",
            {
                "amount": "92440.00",
                "payment_method": "BANK_TRANSFER",
                "bank_account_id": str(self.bank.id),
                "receipt_date": "2026-11-15",
                "wht_deducted": True,
                "wht_challan_no": "CPR-999",
                "client_st_deposited": True,
                "client_st_challan_no": "CST-999",
                "company_st_deposited": True,
            },
            format="json",
        )
        self.assertEqual(p_full.status_code, 200, p_full.data)
        legacy_inv.refresh_from_db()
        self.assertEqual(legacy_inv.client_st_settled_amount, Decimal("1600.00"))
        self.assertEqual(legacy_inv.company_st_settled_amount, Decimal("6400.00"))
        self.assertTrue(legacy_inv.company_st_deposited)
        self.assertEqual(legacy_inv.outstanding_amount, Decimal("0.00"))
        self.assertEqual(legacy_inv.status, ClientInvoiceStatus.PAID)

        # Verify balanced GL journal on receipt with Cash + WHT + 20% ST + 80% ST
        rcpt = legacy_inv.client.client_receipts.order_by("-created_at").first()
        je_r = AccountingPostingService.post_client_receipt(rcpt, user=self.user)
        self.assertEqual(je_r.total_debit, je_r.total_credit)

    def test_salary_hold_blocks_payment_and_full_and_final(self):
        """
        Verifies Salary Hold workflow:
        - Holding an employee's salary keeps them ON HOLD in Pending
        - Blocks salary sheet line disbursement while held
        - Strictly blocks Resign, Terminate, and Full & Final Settlement while any hold exists
        - Once Unheld, both disbursement AND Full & Final succeed.
        """
        from hrm.models import Employee, Department, Designation
        from finance.models import SalarySheet, SalarySheetLine, SalaryHold

        dept = Department.objects.create(company=self.company, name="Security Ops")
        desig = Designation.objects.create(company=self.company, name="Security Guard", code="GRD")
        emp = Employee.objects.create(
            company=self.company,
            employee_code="EMP-HOLD-001",
            first_name="Aslam",
            last_name="Khan",
            department=dept,
            designation=desig,
            employment_status="ACTIVE",
            is_active=True,
        )
        sheet = SalarySheet.objects.create(
            company=self.company,
            month="2026-11",
            title="SALARY SHEET NOV 2026",
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
            days_in_month=30,
            status="FINALIZED",
            total_employees=1,
            total_net_payable=Decimal("35000.00"),
        )
        line = SalarySheetLine.objects.create(
            company=self.company,
            salary_sheet=sheet,
            employee=emp,
            serial_no=1,
            oss_code="EMP-HOLD-001",
            employee_name="Aslam Khan",
            basic_salary=Decimal("35000.00"),
            total_salary=Decimal("35000.00"),
            prorated_salary=Decimal("35000.00"),
            gross_salary_payable=Decimal("35000.00"),
            net_salary_payable=Decimal("35000.00"),
            payment_status="UNPAID",
        )

        # 1. Place Salary HOLD via Finance API
        hold_resp = self.client_api.post(
            "/api/finance/salary-holds/toggle/",
            {"employee_id": str(emp.id), "billing_month": "2026-11", "reason": "Kit verification pending", "held_amount": "35000"},
            format="json",
        )
        self.assertEqual(hold_resp.status_code, 200, hold_resp.data)
        self.assertTrue(hold_resp.data["is_on_hold"])
        line.refresh_from_db()
        self.assertTrue(line.is_stop_payment)

        # 2. Paying held salary line MUST fail
        pay_bad = self.client_api.post(
            f"/api/finance/salary-sheets/{sheet.id}/pay/",
            {"line_ids": [str(line.id)], "treasury_account_id": str(self.bank.id), "payment_date": "2026-11-15"},
            format="json",
        )
        self.assertEqual(pay_bad.status_code, 400)

        # 3. HR Full & Final check shows blocked and Full & Final POST MUST fail
        fnf_chk = self.client_api.get(f"/api/hrm/employees/{emp.id}/full-and-final/")
        self.assertEqual(fnf_chk.status_code, 200)
        self.assertFalse(fnf_chk.data["is_eligible"])
        self.assertTrue(fnf_chk.data["blocked_by_salary_hold"])

        fnf_bad = self.client_api.post(
            f"/api/hrm/employees/{emp.id}/full-and-final/",
            {"settlement_date": "2026-11-15", "reason": "Resigning"},
            format="json",
        )
        self.assertEqual(fnf_bad.status_code, 400)

        # 4. Unhold Salary in Finance -> Payment & Full & Final now succeed
        unhold_resp = self.client_api.post(
            "/api/finance/salary-holds/toggle/",
            {"employee_id": str(emp.id), "billing_month": "2026-11", "reason": "Kit returned"},
            format="json",
        )
        self.assertEqual(unhold_resp.status_code, 200, unhold_resp.data)
        self.assertFalse(unhold_resp.data["is_on_hold"])
        self.assertFalse(SalaryHold.objects.filter(company=self.company, employee=emp, status="HELD").exists())

        pay_ok = self.client_api.post(
            f"/api/finance/salary-sheets/{sheet.id}/pay/",
            {"line_ids": [str(line.id)], "treasury_account_id": str(self.bank.id), "payment_date": "2026-11-15"},
            format="json",
        )
        self.assertEqual(pay_ok.status_code, 200, pay_ok.data)
        line.refresh_from_db()
        self.assertEqual(line.payment_status, "PAID")

        fnf_ok = self.client_api.post(
            f"/api/hrm/employees/{emp.id}/full-and-final/",
            {"settlement_date": "2026-11-15", "reason": "All holds released"},
            format="json",
        )
        self.assertEqual(fnf_ok.status_code, 200, fnf_ok.data)
        emp.refresh_from_db()
        self.assertEqual(emp.employment_status, "DISCHARGED")
        self.assertFalse(emp.is_active)

    def test_hr_auto_hold_undeploy_full_final_and_blacklist_executive_rbac(self):
        """
        Verifies:
        1. Suspend, Confirm OSL, Terminate, Resign automatically undeploy active deployments
           and place remaining unpaid + current month salaries ON HOLD in Finance.
        2. HR Hold Salaries read-only endpoint exposes holds without mutation access.
        3. Full & Final Get Data & Save Settlement calculate 8 deductions, require Finance unhold,
           and mark employee DISCHARGED.
        4. Blacklist Delist / Rehire is strictly restricted to CEO/COO/Admin (Staff/HR get 403)
           and visible/actionable in Executive Command Cockpit.
        """
        from accounts.models import CompanyRole, User
        from hrm.models import Employee, Department, Designation, BlacklistedIndividual, FullAndFinalSettlement
        from operations.models import Deployment, DeploymentStatus
        from finance.models import SalarySheet, SalarySheetLine, SalaryHold
        from rest_framework.test import APIClient

        dept = Department.objects.create(company=self.company, name="Field Operations")
        desig = Designation.objects.create(company=self.company, name="Security Guard", code="SGD")
        sc = self.contract

        # Employee 1: Resigned with prior unpaid Oct + current Nov SalarySheetLines & active deployment
        emp1 = Employee.objects.create(
            company=self.company,
            employee_code="EMP-AUTO-001",
            first_name="Kamran",
            last_name="Raza",
            father_name="Abdul Raza",
            cnic_number="42101-1112223-1",
            phone="03001112223",
            department=dept,
            designation=desig,
            hire_date=date(2026, 1, 10),
            employment_status="ACTIVE",
            is_active=True,
            doc_charges_enabled=True,
            doc_charges_amount=Decimal("1500.00"),
        )
        dep1 = Deployment.objects.create(
            company=self.company,
            employee=emp1,
            site=self.site_a,
            service_contract=sc,
            designation=desig,
            start_date=date(2026, 10, 1),
            status=DeploymentStatus.ACTIVE,
        )
        oct_sheet = SalarySheet.objects.create(
            company=self.company,
            month="2026-10",
            title="OCT 2026 SHEET",
            period_start=date(2026, 10, 1),
            period_end=date(2026, 10, 31),
            days_in_month=31,
            status="FINALIZED",
            total_employees=1,
            total_net_payable=Decimal("32000.00"),
        )
        oct_line = SalarySheetLine.objects.create(
            company=self.company,
            salary_sheet=oct_sheet,
            employee=emp1,
            serial_no=1,
            oss_code="EMP-AUTO-001",
            employee_name="Kamran Raza",
            basic_salary=Decimal("32000.00"),
            paid_shifts=Decimal("30"),
            prorated_salary=Decimal("32000.00"),
            gross_salary_payable=Decimal("32000.00"),
            net_salary_payable=Decimal("32000.00"),
            payment_status="UNPAID",
        )

        # Resign emp1 in Nov 2026 -> must auto-undeploy AND hold BOTH 2026-10 & 2026-11
        resign_res = self.client_api.post(
            f"/api/hrm/employees/{emp1.id}/resign/",
            {"resignation_date": "2026-11-18", "last_working_date": "2026-11-18", "reason": "Leaving city"},
            format="json",
        )
        self.assertEqual(resign_res.status_code, 200, resign_res.data)
        dep1.refresh_from_db()
        self.assertEqual(dep1.status, DeploymentStatus.RELIEVED)
        held_months = set(
            SalaryHold.objects.filter(company=self.company, employee=emp1, status="HELD").values_list("billing_month", flat=True)
        )
        self.assertEqual(held_months, {"2026-10", "2026-11"})
        oct_line.refresh_from_db()
        self.assertTrue(oct_line.is_stop_payment)

        # HR read-only endpoint sees both holds
        hr_holds = self.client_api.get("/api/hrm/employees/held-salaries/?status=HELD")
        self.assertEqual(hr_holds.status_code, 200)
        self.assertTrue(hr_holds.data["read_only"])
        self.assertGreaterEqual(hr_holds.data["count"], 2)

        # Cannot pay Oct line OR save F&F while held
        self.assertEqual(
            self.client_api.post(
                f"/api/finance/salary-sheets/{oct_sheet.id}/pay/",
                {"line_ids": [str(oct_line.id)], "treasury_account_id": str(self.bank.id), "payment_date": "2026-11-20"},
                format="json",
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client_api.post(
                "/api/hrm/full-and-final/save-settlement/",
                {"employee_id": str(emp1.id), "date_of_discharge": "2026-11-20", "reason_for_discharge": "Settling"},
                format="json",
            ).status_code,
            400,
        )

        # Finance unholds all months for emp1 -> F&F Get Data & Save succeed & mark DISCHARGED
        rel_res = self.client_api.post(
            "/api/finance/salary-holds/release/",
            {"employee_id": str(emp1.id), "reason": "Cleared by Finance"},
            format="json",
        )
        self.assertEqual(rel_res.status_code, 200, rel_res.data)

        get_data_res = self.client_api.get(f"/api/hrm/full-and-final/get-data/?employee_id={emp1.id}&date_of_discharge=2026-11-20")
        self.assertEqual(get_data_res.status_code, 200, get_data_res.data)
        self.assertFalse(get_data_res.data["blocked_by_salary_hold"])
        self.assertEqual(get_data_res.data["father_name"], "Abdul Raza")
        self.assertEqual(Decimal(str(get_data_res.data["calculation"]["calculated_salary"])), Decimal("32000.00"))
        self.assertEqual(Decimal(str(get_data_res.data["calculation"]["document_charges_deduction"])), Decimal("1500.00"))

        save_fnf_res = self.client_api.post(
            "/api/hrm/full-and-final/save-settlement/",
            {
                "employee_id": str(emp1.id),
                "date_of_discharge": "2026-11-20",
                "rate_salary": "32000",
                "present_days": "30",
                "calculated_salary": "32000",
                "ot_hours": "8",
                "ot_amount": "1200",
                "total_additions": "500",
                "advance_deduction": "1000",
                "penalty_deduction": "200",
                "other_deduction": "100",
                "mess_deduction": "300",
                "eobi_deduction": "250",
                "admin_deduction": "150",
                "insurance_deduction": "200",
                "document_charges_deduction": "1500",
                "reason_for_discharge": "Full & Final settled cleanly",
            },
            format="json",
        )
        self.assertEqual(save_fnf_res.status_code, 200, save_fnf_res.data)
        emp1.refresh_from_db()
        self.assertEqual(emp1.employment_status, "DISCHARGED")
        self.assertFalse(emp1.is_active)
        fnf_obj = FullAndFinalSettlement.objects.get(company=self.company, employee=emp1)
        self.assertEqual(fnf_obj.net_salary, Decimal("30000.00"))

        # Employee 2: Suspend -> auto-undeploy & auto-hold; Report OSL -> Confirm OSL -> auto-undeploy & auto-hold
        emp2 = Employee.objects.create(
            company=self.company,
            employee_code="EMP-AUTO-002",
            first_name="Salman",
            last_name="Tariq",
            cnic_number="42101-2223334-1",
            phone="03002223334",
            department=dept,
            designation=desig,
            employment_status="ACTIVE",
            is_active=True,
        )
        dep2 = Deployment.objects.create(
            company=self.company,
            employee=emp2,
            site=self.site_a,
            service_contract=sc,
            designation=desig,
            start_date=date(2026, 11, 1),
            status=DeploymentStatus.ACTIVE,
        )
        susp_res = self.client_api.post(
            f"/api/hrm/employees/{emp2.id}/suspend/",
            {"effective_date": "2026-11-12", "reason": "Investigation"},
            format="json",
        )
        self.assertEqual(susp_res.status_code, 200, susp_res.data)
        dep2.refresh_from_db()
        self.assertEqual(dep2.status, DeploymentStatus.RELIEVED)
        self.assertTrue(SalaryHold.objects.filter(company=self.company, employee=emp2, billing_month="2026-11", status="HELD").exists())

        # Employee 3: Report OSL -> Confirm OSL -> auto-undeploy & auto-hold; plus Terminate -> Blacklist -> RBAC Delist
        emp_osl = Employee.objects.create(
            company=self.company,
            employee_code="EMP-AUTO-OSL",
            first_name="Asif",
            last_name="Javed",
            cnic_number="42101-4445556-1",
            phone="03004445556",
            department=dept,
            designation=desig,
            employment_status="ACTIVE",
            is_active=True,
        )
        dep_osl = Deployment.objects.create(
            company=self.company,
            employee=emp_osl,
            site=self.site_a,
            service_contract=sc,
            designation=desig,
            start_date=date(2026, 11, 1),
            status=DeploymentStatus.ACTIVE,
        )
        self.assertEqual(
            self.client_api.post(
                f"/api/hrm/employees/{emp_osl.id}/report-osl/",
                {"effective_date": "2026-11-14", "reason": "Absent without notice"},
                format="json",
            ).status_code,
            200,
        )
        confirm_osl_res = self.client_api.post(
            f"/api/hrm/employees/{emp_osl.id}/confirm-osl/",
            {"effective_date": "2026-11-16", "reason": "Confirmed absconded"},
            format="json",
        )
        self.assertEqual(confirm_osl_res.status_code, 200, confirm_osl_res.data)
        dep_osl.refresh_from_db()
        self.assertEqual(dep_osl.status, DeploymentStatus.RELIEVED)
        self.assertTrue(SalaryHold.objects.filter(company=self.company, employee=emp_osl, billing_month="2026-11", status="HELD").exists())

        # Employee 4: Terminate -> auto-undeploy & auto-hold & Blacklist -> RBAC Delist check
        emp3 = Employee.objects.create(
            company=self.company,
            employee_code="EMP-AUTO-003",
            first_name="Waqar",
            last_name="Ahmed",
            cnic_number="42101-3334445-1",
            phone="03003334445",
            department=dept,
            designation=desig,
            employment_status="ACTIVE",
            is_active=True,
        )
        self.assertEqual(
            self.client_api.post(
                f"/api/hrm/employees/{emp3.id}/terminate/",
                {"effective_date": "2026-11-22", "reason": "Misconduct"},
                format="json",
            ).status_code,
            200,
        )
        bl_entry = BlacklistedIndividual.objects.get(company=self.company, employee=emp3, is_active_blacklist=True)

        # HR Manager / Staff user MUST be forbidden (403) from Blacklist Delist
        hr_role = CompanyRole.objects.create(company=self.company, name="HR Manager", code="HR_MANAGER", permissions=[])
        hr_staff_user = User.objects.create_user(
            username="hr_staff_test",
            password="Password123!",
            company=self.company,
            role="staff",
            is_staff=True,
            company_role=hr_role,
        )
        staff_api = APIClient()
        staff_api.force_authenticate(user=hr_staff_user)
        self.assertEqual(staff_api.get("/api/hrm/blacklist/access/").data["can_delist"], False)
        self.assertEqual(
            staff_api.post(f"/api/hrm/blacklist/{bl_entry.id}/delist/", {"removal_reason": "Try"}, format="json").status_code,
            403,
        )

        # CEO / COO / Admin can view Blacklisted Staff in Executive Command Cockpit & delist
        exec_res = self.client_api.get("/api/reports/executive-command/")
        self.assertEqual(exec_res.status_code, 200)
        self.assertTrue(any(item["id"] == str(bl_entry.id) for item in exec_res.data["blacklisted_employees"]))
        self.assertTrue(exec_res.data["blacklist_summary"]["can_manage_blacklist"])

        delist_ok = self.client_api.post(
            "/api/reports/executive-command/action/",
            {"item_id": str(bl_entry.id), "category": "BLACKLIST_DELIST", "action": "APPROVE", "notes": "CEO approved clearance"},
            format="json",
        )
        self.assertEqual(delist_ok.status_code, 200, delist_ok.data)
        bl_entry.refresh_from_db()
        self.assertFalse(bl_entry.is_active_blacklist)
