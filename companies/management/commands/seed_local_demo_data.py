"""
companies/management/commands/seed_local_demo_data.py

Seeds comprehensive, realistic demo data for LOCAL TESTING:
- Company: One Security (PVT LTD) (Security vertical)
- Subscription & all platform modules enabled
- Security Finance Configuration & Bank Account (Meezan Bank) + Payment Modes
- Demo users: oss_admin (Admin/Superuser), oss_manager (Manager), Zorvex (Admin)
- HRM: Designations, Departments, Shifts, 16 Security Guards with OSS codes & salary preferences
- CRM: Clients (Denning, Cafe Xander, Ahsan Feeds, Bilal Metal, Pak Petro, Table Top, Mr. Ali Raza)
- Security CRM: ClientLocations (Denning Seaview, Pechs, Nazimabad, Islamabad, etc. with food allowance rules)
- Operations: OperationalSites, ServiceContracts, Posts, Deployments, DailyDutyPay muster records
- Temporary Services: Completed TSR with manpower breakdown + linked ClientInvoice INV-202611-344
- Monthly Invoices: Denning Seaview monthly invoice INV-202611-338
- Monthly Salary Sheet: SS-202610-1 for October 2026
- Stores & Armory: Central Store, Weapons, Uniforms, Security Equipment with stock balances
- Vendors: Uniform, Gear, and Ammo vendors

Run with:
    python manage.py seed_local_demo_data
"""
import os
import random
from decimal import Decimal
from datetime import date, datetime, time, timedelta, timezone as dt_timezone

from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from companies.models import Company
from accounts.models import User
from subscriptions.models import SubscriptionPlan, CompanySubscription
from platform_core.models import ModuleDefinition, CompanyModule, Warehouse
from finance.models import (
    BankAccount, SecurityFinanceConfiguration, Currency,
    FinancePaymentMode, EmployeePayrollPreference,
    SalarySheet, SalarySheetLine
)
from hrm.models import (
    Department, Designation, Shift, Employee, Employment,
    AttendanceStatus
)
from crm.models import CRMEntity
from security_crm.models import ClientLocation
from operations.models import (
    OperationalSite, ServiceContract, ContractRate, SecurityPost,
    Deployment, DailyDutyPay, DutyType,
    TemporaryServiceRequest, TemporaryServiceLine,
    SecurityStoreProfile, SecurityItemProfile
)
from inventory.models import Category, Item, InventoryBalance
from purchasing.models import Vendor
from billing.models import (
    ClientInvoice, ClientInvoiceLine, ClientInvoiceStatus
)


class Command(BaseCommand):
    help = "Seeds comprehensive demo data for local database testing."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("=================================================="))
        self.stdout.write(self.style.NOTICE("STARTING LOCAL DATABASE DEMO DATA SEEDING..."))
        self.stdout.write(self.style.NOTICE("=================================================="))

        with transaction.atomic():
            # 1. System Modules
            self.stdout.write("1. Seeding system module definitions...")
            try:
                call_command('seed_modules')
            except Exception as e:
                self.stdout.write(self.style.WARNING(f"   seed_modules notice: {e}"))

            # 2. Subscription Plan
            plan, _ = SubscriptionPlan.objects.get_or_create(
                name='Enterprise Security Plan',
                defaults={'price': Decimal('299.00'), 'max_users': 100}
            )

            # 3. Company
            company, created = Company.objects.get_or_create(
                name='One Security (PVT LTD)',
                defaults={
                    'domain': 'onesecurity.localhost',
                    'business_type': 'security',
                    'is_active': True,
                    'address': 'Pent House at "Carlton Courts", Plot No. P-52-2, Main Korangi Road, Phase 2 Extension, DHA Karachi',
                    'phone': '021-35384111',
                    'tax_id': '3657889-4',
                }
            )
            if not created:
                company.business_type = 'security'
                company.is_active = True
                company.address = 'Pent House at "Carlton Courts", Plot No. P-52-2, Main Korangi Road, Phase 2 Extension, DHA Karachi'
                company.phone = '021-35384111'
                company.tax_id = '3657889-4'
                company.save()
            self.stdout.write(self.style.SUCCESS(f"2. Company ready: {company.name} ({company.id})"))

            # 4. Company Subscription & Module Activation
            CompanySubscription.objects.get_or_create(
                company=company,
                plan=plan,
                defaults={
                    'start_date': timezone.now().date() - timedelta(days=30),
                    'end_date': timezone.now().date() + timedelta(days=365)
                }
            )
            for m_def in ModuleDefinition.objects.all():
                CompanyModule.objects.get_or_create(
                    company=company,
                    module=m_def,
                    defaults={'enabled': True}
                )

            # 5. Financial Foundation & Chart of Accounts
            self.stdout.write("3. Provisioning Chart of Accounts & Financial Foundation...")
            try:
                from finance.services.period_service import ensure_open_period_and_foundation
                ensure_open_period_and_foundation(company, timezone.now().date())
            except Exception as f_err:
                self.stdout.write(self.style.WARNING(f"   Financial foundation note: {f_err}"))

            curr_pkr, _ = Currency.objects.get_or_create(
                code='PKR',
                company=company,
                defaults={'name': 'Pakistani Rupee', 'symbol': 'Rs', 'decimal_places': 2, 'is_base_currency': True}
            )

            from finance.models import ChartOfAccount
            coa_bank = ChartOfAccount.objects.filter(company=company, account_name__icontains='Bank').first()
            if not coa_bank:
                coa_bank = ChartOfAccount.objects.filter(company=company, account_type='ASSET').first()
            if not coa_bank:
                coa_bank = ChartOfAccount.objects.create(
                    company=company,
                    account_code='1010',
                    account_name='Meezan Bank Operations Account',
                    account_type='ASSET',
                    is_active=True
                )

            bank_acc, _ = BankAccount.objects.get_or_create(
                company=company,
                account_number='0101-0105234567',
                defaults={
                    'bank_name': 'Meezan Bank Limited',
                    'account_title': 'One Security (PVT LTD)',
                    'iban': 'PK36MEZN0001010105234567',
                    'branch_name': 'Main Korangi Road Branch, DHA Karachi',
                    'chart_of_account': coa_bank,
                    'currency': curr_pkr,
                    'is_active': True,
                }
            )
            if not bank_acc.chart_of_account:
                bank_acc.chart_of_account = coa_bank
                bank_acc.save(update_fields=['chart_of_account'])

            # Security Finance Configuration
            sec_cfg, _ = SecurityFinanceConfiguration.objects.get_or_create(
                company=company,
                defaults={
                    'default_bank_account': bank_acc,
                    'default_currency': curr_pkr,
                    'is_active': True
                }
            )

            # Payment Modes
            pay_mode_bank, _ = FinancePaymentMode.objects.get_or_create(
                company=company,
                name='Bank Transfer',
                defaults={'code': 'MB', 'is_default': True, 'is_active': True}
            )
            pay_mode_cash, _ = FinancePaymentMode.objects.get_or_create(
                company=company,
                name='Cash',
                defaults={'code': 'CASH', 'is_default': False, 'is_active': True}
            )
            pay_mode_cheque, _ = FinancePaymentMode.objects.get_or_create(
                company=company,
                name='Cheque',
                defaults={'code': 'CHQ', 'is_default': False, 'is_active': True}
            )

            # 6. Users for Testing
            self.stdout.write("4. Creating demo login users...")
            demo_users = [
                {
                    'username': 'oss_admin',
                    'email': 'admin@oss.com.pk',
                    'role': 'admin',
                    'is_staff': True,
                    'is_superuser': True,
                    'first_name': 'OSS',
                    'last_name': 'Administrator',
                },
                {
                    'username': 'oss_manager',
                    'email': 'manager@oss.com.pk',
                    'role': 'manager',
                    'is_staff': True,
                    'is_superuser': False,
                    'first_name': 'Operations',
                    'last_name': 'Manager',
                },
                {
                    'username': 'Zorvex',
                    'email': 'zorvex@gmail.com',
                    'role': 'admin',
                    'is_staff': True,
                    'is_superuser': True,
                    'first_name': 'Zorvex',
                    'last_name': 'Admin',
                }
            ]

            for u_data in demo_users:
                user = User._base_manager.filter(username__iexact=u_data['username']).first()
                if not user:
                    user = User.objects.create(
                        username=u_data['username'],
                        email=u_data['email'],
                        company=company,
                        role=u_data['role'],
                        access_mode='FULL_COMPANY',
                        is_staff=u_data['is_staff'],
                        is_superuser=u_data['is_superuser'],
                        first_name=u_data['first_name'],
                        last_name=u_data['last_name']
                    )
                else:
                    user.company = company
                    user.role = u_data['role']
                    user.access_mode = 'FULL_COMPANY'
                    user.is_staff = u_data['is_staff']
                    user.is_superuser = u_data['is_superuser']
                user.set_password('password123')
                user.save()
                self.stdout.write(self.style.SUCCESS(f"   User: {user.username} (Pass: password123) -> Role: {user.role}"))

            # 7. HRM Setup: Department, Designations, Shifts
            self.stdout.write("5. Seeding HRM master data...")
            dept_ops, _ = Department.objects.get_or_create(company=company, name='Security Operations')
            dept_admin, _ = Department.objects.get_or_create(company=company, name='Administration')

            desig_guard_civ, _ = Designation.objects.get_or_create(company=company, name='Security Guard (Civil)')
            desig_guard_army, _ = Designation.objects.get_or_create(company=company, name='Security Guard (Ex-Army)')
            desig_sup_civ, _ = Designation.objects.get_or_create(company=company, name='Supervisor (Civil)')
            desig_lady, _ = Designation.objects.get_or_create(company=company, name='Lady Searcher')
            desig_cctv, _ = Designation.objects.get_or_create(company=company, name='CCTV Operator')

            shift_day, _ = Shift.objects.get_or_create(
                company=company,
                code='SHIFT-DAY',
                defaults={'name': 'Day Shift (12h)', 'start_time': time(8, 0), 'end_time': time(20, 0), 'is_overnight': False}
            )
            shift_night, _ = Shift.objects.get_or_create(
                company=company,
                code='SHIFT-NIGHT',
                defaults={'name': 'Night Shift (12h)', 'start_time': time(20, 0), 'end_time': time(8, 0), 'is_overnight': True}
            )

            # 8. Employees / Security Guards
            guards_data = [
                ('001887', 'Abdul', 'Rasheed', desig_guard_civ, 45000),
                ('001907', 'Noor', 'Mohammad', desig_guard_civ, 45000),
                ('002244', 'Zafar', 'Javed', desig_sup_civ, 60000),
                ('002280', 'Jamsher', 'Ahmed', desig_guard_civ, 45000),
                ('002403', 'Mohammad', 'Ameer', desig_guard_civ, 45000),
                ('002404', 'Rashid', 'Khan', desig_guard_civ, 45000),
                ('002547', 'Abdul', 'Hakeem', desig_guard_civ, 45000),
                ('002579', 'Najeeb', 'Hussain', desig_guard_civ, 45000),
                ('002582', 'Farooq', 'Ali', desig_guard_civ, 45000),
                ('002601', 'Fatima', 'Bibi', desig_lady, 45000),
                ('002615', 'Tariq', 'Mehmood', desig_guard_army, 48000),
                ('002630', 'Ghulam', 'Nabi', desig_sup_civ, 62000),
                ('002645', 'Muhammad', 'Ramzan', desig_guard_civ, 23000),
                ('002650', 'Ashraf', 'Raza', desig_guard_civ, 62000),
                ('002660', 'Saleem', 'Jamali', desig_guard_civ, 44000),
                ('002675', 'Matloob', 'Hussain', desig_guard_civ, 62000),
            ]

            guard_objs = []
            for code, fn, ln, desig, sal in guards_data:
                emp, created = Employee.objects.get_or_create(
                    company=company,
                    employee_code=code,
                    defaults={
                        'first_name': fn,
                        'last_name': ln,
                        'designation': desig,
                        'department': dept_ops,
                        'hire_date': date(2025, 1, 1),
                        'employment_status': 'ACTIVE',
                        'is_active': True,
                        'cnic_number': f"42101-{random.randint(1000000, 9999999)}-1",
                        'phone': f"0300{random.randint(1000000, 9999999)}",
                    }
                )
                if not created:
                    emp.designation = desig
                    emp.is_active = True
                    emp.employment_status = 'ACTIVE'
                    emp.save()

                # Payroll Preference
                EmployeePayrollPreference.objects.get_or_create(
                    company=company,
                    employee=emp,
                    defaults={
                        'payment_mode': pay_mode_bank,
                        'payment_mode_name': pay_mode_bank.name,
                        'four_hrs_ot_enabled': True,
                        'site_allowance_enabled': True
                    }
                )
                guard_objs.append((emp, desig, sal))

            self.stdout.write(self.style.SUCCESS(f"   Created {len(guard_objs)} guards & staff."))

            # 9. CRM Clients, ClientLocations & Operational Sites
            self.stdout.write("6. Seeding CRM Clients, ClientLocations & Operational Sites...")
            clients_data = [
                ('Denning', '3657889-1', [
                    ('Denning Seaview', Decimal('0.00')),
                    ('Denning Pechs', Decimal('0.00')),
                    ('Denning Nazimabad', Decimal('0.00')),
                    ('Denning Mr. Naeem Mc', Decimal('0.00')),
                    ('Denning Korangi', Decimal('0.00')),
                    ('Denning Islamabad', Decimal('5000.00')),
                    ('Denning Hostel BTK', Decimal('5000.00')),
                    ('Denning Head Office', Decimal('5000.00')),
                ]),
                ('Cafe Xander', '4587123-2', [('Cafe Xander Clifton', Decimal('0.00'))]),
                ('Ahsan Feeds Matiari', '5521478-3', [('Ahsan Feeds Matiari', Decimal('0.00'))]),
                ('Bilal Metal Plant', '6632145-4', [('Bilal Metal Plant PQ', Decimal('0.00'))]),
                ('Pak Petro Chemical', '7741258-5', [('Pak Petro Chemical Unit 3', Decimal('0.00'))]),
                ('Table Top', '8852369-6', [('Table Top Tipu Sultan', Decimal('0.00'))]),
                ('Mr. Ali Raza', '9963258-7', [('Mr. Ali Raza residence', Decimal('0.00'))]),
            ]

            all_sites = []
            denning_sites = []
            ali_raza_site = None
            crm_lookup = {}

            for c_name, ntn, site_specs in clients_data:
                c_entity, _ = CRMEntity.objects.get_or_create(
                    company=company,
                    name=c_name,
                    defaults={
                        'entity_type': 'CUSTOMER',
                        'active': True,
                        'tax_number': ntn,
                        'status': 'ACTIVE',
                        'display_name': c_name,
                    }
                )
                crm_lookup[c_name] = c_entity

                # Contract for Client
                contract, _ = ServiceContract.objects.get_or_create(
                    company=company,
                    crm_entity=c_entity,
                    contract_code=f"SC-{c_name[:4].upper()}-2026",
                    defaults={
                        'start_date': date(2026, 1, 1),
                        'status': 'ACTIVE',
                        'notes': f'Commercial security contract for {c_name}'
                    }
                )

                # Contract Rates
                ContractRate.objects.get_or_create(
                    company=company, service_contract=contract, designation=desig_guard_civ,
                    defaults={'billing_rate': Decimal('45000.00'), 'pay_rate': Decimal('32000.00'), 'effective_date': date(2026, 1, 1)}
                )
                ContractRate.objects.get_or_create(
                    company=company, service_contract=contract, designation=desig_guard_army,
                    defaults={'billing_rate': Decimal('48000.00'), 'pay_rate': Decimal('35000.00'), 'effective_date': date(2026, 1, 1)}
                )
                ContractRate.objects.get_or_create(
                    company=company, service_contract=contract, designation=desig_sup_civ,
                    defaults={'billing_rate': Decimal('60000.00'), 'pay_rate': Decimal('45000.00'), 'effective_date': date(2026, 1, 1)}
                )
                ContractRate.objects.get_or_create(
                    company=company, service_contract=contract, designation=desig_lady,
                    defaults={'billing_rate': Decimal('45000.00'), 'pay_rate': Decimal('32000.00'), 'effective_date': date(2026, 1, 1)}
                )

                for s_name, food_allow in site_specs:
                    # ClientLocation
                    cloc, _ = ClientLocation.objects.get_or_create(
                        company=company,
                        customer=c_entity,
                        name=s_name,
                        defaults={
                            'is_active': True,
                            'food_allowance': food_allow,
                            'eobi_enabled': True,
                            'eobi_rate': Decimal('1500.00'),
                            'sessi_enabled': False,
                            'admin_charges_enabled': True,
                            'admin_charges_percentage': Decimal('1.00'),
                            'insurance_enabled': True,
                            'insurance_percentage': Decimal('1.00'),
                        }
                    )
                    if cloc.food_allowance != food_allow:
                        cloc.food_allowance = food_allow
                        cloc.save(update_fields=['food_allowance'])

                    # OperationalSite
                    site, _ = OperationalSite.objects.get_or_create(
                        company=company,
                        name=s_name,
                        defaults={
                            'crm_entity': c_entity,
                            'is_active': True,
                            'address': f"{s_name}, Karachi, Pakistan",
                        }
                    )
                    contract.sites.add(site)
                    all_sites.append((c_entity, contract, site))
                    if c_name == 'Denning':
                        denning_sites.append(site)
                    if c_name == 'Mr. Ali Raza':
                        ali_raza_site = site

            # 10. Posts on Sites
            self.stdout.write("7. Creating security posts on sites...")
            created_posts = []
            for c_entity, contract, site in all_sites:
                if 'Seaview' in site.name:
                    p1, _ = SecurityPost.objects.get_or_create(company=company, site=site, post_name='Main Gate Guard', defaults={'required_designation': desig_guard_civ, 'required_headcount': 5, 'daily_pay_rate': Decimal('1500.00'), 'is_active': True})
                    p2, _ = SecurityPost.objects.get_or_create(company=company, site=site, post_name='Armed Perimeter Post', defaults={'required_designation': desig_guard_army, 'required_headcount': 1, 'daily_pay_rate': Decimal('1600.00'), 'is_active': True})
                    p3, _ = SecurityPost.objects.get_or_create(company=company, site=site, post_name='Visitor Search Lady Post', defaults={'required_designation': desig_lady, 'required_headcount': 1, 'daily_pay_rate': Decimal('1500.00'), 'is_active': True})
                    p4, _ = SecurityPost.objects.get_or_create(company=company, site=site, post_name='Shift Supervisor Post', defaults={'required_designation': desig_sup_civ, 'required_headcount': 2, 'daily_pay_rate': Decimal('2000.00'), 'is_active': True})
                    created_posts.extend([p1, p2, p3, p4])
                else:
                    p, _ = SecurityPost.objects.get_or_create(
                        company=company, site=site, post_name=f"{site.name} Guard Post",
                        defaults={'required_designation': desig_guard_civ, 'required_headcount': 2, 'daily_pay_rate': Decimal('1500.00'), 'is_active': True}
                    )
                    created_posts.append(p)

            # 11. Deployments (Guard assignment to Sites & Posts)
            self.stdout.write("8. Creating Guard Deployments to sites...")
            post_count = len(created_posts)
            for idx, (emp, desig, sal) in enumerate(guard_objs):
                post = created_posts[idx % post_count]
                Deployment.objects.get_or_create(
                    company=company,
                    employee=emp,
                    site=post.site,
                    post=post,
                    defaults={
                        'crm_entity': post.site.crm_entity,
                        'service_contract': ServiceContract.objects.filter(company=company, crm_entity=post.site.crm_entity).first(),
                        'designation': desig,
                        'assignment_type': 'PERMANENT',
                        'start_date': date(2026, 1, 1),
                        'status': 'ACTIVE',
                        'location_monthly_salary': Decimal(str(sal))
                    }
                )

            # 12. Duty Muster Records (DailyDutyPay) for Current Month
            self.stdout.write("9. Generating duty muster records for current month (Days 1 to 20)...")
            today = timezone.now().date()
            curr_year = today.year
            curr_month = today.month

            if post_count > 0:
                duties_to_create = []
                for day_num in range(1, 21):
                    try:
                        duty_d = date(curr_year, curr_month, day_num)
                    except ValueError:
                        continue
                    for idx, (emp, desig, sal) in enumerate(guard_objs):
                        post = created_posts[idx % post_count]
                        att_status = AttendanceStatus.PRESENT
                        duty_tp = DutyType.PRIMARY

                        if day_num % 7 == 0:
                            att_status = AttendanceStatus.WORKED_WEEKLY_OFF
                        elif day_num % 11 == 0:
                            att_status = AttendanceStatus.OVERTIME
                            duty_tp = DutyType.OVERTIME

                        daily_rate = Decimal(str(sal)) / Decimal('30.00')

                        duties_to_create.append(
                            DailyDutyPay(
                                company=company,
                                employee=emp,
                                duty_date=duty_d,
                                duty_type=duty_tp,
                                attendance_status=att_status,
                                site=post.site,
                                post=post,
                                daily_payable_rate=daily_rate.quantize(Decimal('0.01')),
                                payable_amount=daily_rate.quantize(Decimal('0.01')),
                                currency=curr_pkr
                            )
                        )
                DailyDutyPay.objects.filter(company=company, duty_date__year=curr_year, duty_date__month=curr_month).delete()
                DailyDutyPay.objects.bulk_create(duties_to_create)
                self.stdout.write(self.style.SUCCESS(f"   Created {len(duties_to_create)} DailyDutyPay muster records."))

            # 13. Temporary Service Request & Invoice INV-202611-344
            self.stdout.write("10. Seeding Temporary Service Request & Client Invoice INV-202611-344...")
            ali_client = crm_lookup.get('Mr. Ali Raza')
            if ali_client:
                temp_start = datetime(2026, 11, 11, 8, 0, tzinfo=dt_timezone.utc)
                temp_end = datetime(2026, 11, 11, 20, 0, tzinfo=dt_timezone.utc)

                ts_req, _ = TemporaryServiceRequest.objects.get_or_create(
                    company=company,
                    crm_entity=ali_client,
                    reference_number='TSR-202611-001',
                    defaults={
                        'title': 'Mr. Ali Raza residence-- temporary service',
                        'site_name': 'Mr. Ali Raza residence',
                        'operational_site': ali_raza_site,
                        'start_datetime': temp_start,
                        'end_datetime': temp_end,
                        'status': 'COMPLETED',
                        'billing_type': 'STANDALONE',
                        'total_manpower_cost': Decimal('128000.00'),
                        'total_equipment_cost': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'grand_total': Decimal('128000.00'),
                    }
                )

                # Lines
                ts_req.lines.all().delete()
                TemporaryServiceLine.objects.create(
                    company=company,
                    temporary_service=ts_req,
                    line_type='MANPOWER',
                    designation=desig_guard_civ,
                    required_headcount=4,
                    billing_rate=Decimal('25000.00'),
                    days_count=1,
                    total_amount=Decimal('100000.00')
                )
                TemporaryServiceLine.objects.create(
                    company=company,
                    temporary_service=ts_req,
                    line_type='MANPOWER',
                    designation=desig_sup_civ,
                    required_headcount=1,
                    billing_rate=Decimal('28000.00'),
                    days_count=1,
                    total_amount=Decimal('28000.00')
                )

                # Draft Invoice INV-202611-344
                inv_344, _ = ClientInvoice.objects.get_or_create(
                    company=company,
                    invoice_number='INV-202611-344',
                    defaults={
                        'client': ali_client,
                        'billing_month': '2026-11',
                        'period_start': date(2026, 11, 11),
                        'period_end': date(2026, 11, 11),
                        'invoice_date': date(2026, 11, 17),
                        'due_date': date(2026, 12, 2),
                        'currency': curr_pkr,
                        'payment_terms': 'NET_15',
                        'subtotal': Decimal('128000.00'),
                        'tax_amount': Decimal('0.00'),
                        'grand_total': Decimal('128000.00'),
                        'status': ClientInvoiceStatus.DRAFT,
                        'notes': f"Temporary Event Service: Mr. Ali Raza residence (Mr. Ali Raza residence) [TSR:{ts_req.id}] [TEMPORARY_SERVICE] [FMT:CHEQUE]"
                    }
                )
                inv_344.lines.all().delete()
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=inv_344,
                    line_type='TEMPORARY_SERVICE',
                    designation=desig_guard_civ,
                    description='Security Guard (Civil) @ Mr. Ali Raza residence',
                    quantity=Decimal('4.00'),
                    unit_rate=Decimal('25000.00'),
                    line_subtotal=Decimal('100000.00'),
                    total_amount=Decimal('100000.00')
                )
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=inv_344,
                    line_type='TEMPORARY_SERVICE',
                    designation=desig_sup_civ,
                    description='Supervisor (Civil) @ Mr. Ali Raza residence',
                    quantity=Decimal('1.00'),
                    unit_rate=Decimal('28000.00'),
                    line_subtotal=Decimal('28000.00'),
                    total_amount=Decimal('28000.00')
                )
                self.stdout.write(self.style.SUCCESS("   Invoice INV-202611-344 seeded with 2 staff lines & exact date."))

            # 14. Denning Monthly Invoice INV-202611-338
            self.stdout.write("11. Seeding Denning Monthly Invoice INV-202611-338...")
            denning_client = crm_lookup.get('Denning')
            if denning_client and denning_sites:
                den_seaview = denning_sites[0]
                inv_338, _ = ClientInvoice.objects.get_or_create(
                    company=company,
                    invoice_number='INV-202611-338',
                    defaults={
                        'client': denning_client,
                        'billing_month': '2026-11',
                        'period_start': date(2026, 11, 1),
                        'period_end': date(2026, 11, 30),
                        'invoice_date': date(2026, 11, 12),
                        'due_date': date(2026, 12, 12),
                        'currency': curr_pkr,
                        'payment_terms': 'NET_30',
                        'subtotal': Decimal('501000.00'),
                        'tax_amount': Decimal('5040.00'),
                        'grand_total': Decimal('506040.00'),
                        'status': ClientInvoiceStatus.DRAFT,
                        'notes': f"Security Services - Denning Seaview (2026-11) [MODE:CONTRACT_RATE] [SITE:{den_seaview.id}] [FMT:CHEQUE]"
                    }
                )
                inv_338.lines.all().delete()
                # 1. Lady Searcher
                ClientInvoiceLine.objects.create(
                    company=company, invoice=inv_338, line_type='REGULAR_SERVICE',
                    description='Lady Searcher @ Denning Seaview',
                    quantity=Decimal('1.00'), unit_rate=Decimal('45000.00'), line_subtotal=Decimal('45000.00'), total_amount=Decimal('45000.00')
                )
                # 2. Security Guard (Civil)
                ClientInvoiceLine.objects.create(
                    company=company, invoice=inv_338, line_type='REGULAR_SERVICE',
                    description='Security Guard (Civil) @ Denning Seaview',
                    quantity=Decimal('5.00'), unit_rate=Decimal('45000.00'), line_subtotal=Decimal('225000.00'), total_amount=Decimal('225000.00')
                )
                # 3. Security Guard (Ex-Army)
                ClientInvoiceLine.objects.create(
                    company=company, invoice=inv_338, line_type='REGULAR_SERVICE',
                    description='Security Guard (Ex-Army) @ Denning Seaview',
                    quantity=Decimal('1.00'), unit_rate=Decimal('48000.00'), line_subtotal=Decimal('48000.00'), total_amount=Decimal('48000.00')
                )
                # 4. Supervisor (Civil)
                ClientInvoiceLine.objects.create(
                    company=company, invoice=inv_338, line_type='REGULAR_SERVICE',
                    description='Supervisor (Civil) @ Denning Seaview',
                    quantity=Decimal('2.00'), unit_rate=Decimal('60000.00'), line_subtotal=Decimal('120000.00'), total_amount=Decimal('120000.00')
                )
                self.stdout.write(self.style.SUCCESS("   Invoice INV-202611-338 seeded matching permanent invoice standard."))

            # 15. Monthly Salary Sheet SS-202610-1
            self.stdout.write("12. Seeding Finalized Monthly Salary Sheet SS-202610-1...")
            sal_sheet, _ = SalarySheet.objects.get_or_create(
                company=company,
                sheet_number='SS-202610-1',
                defaults={
                    'month': '2026-10',
                    'title': 'Monthly Salary Sheet - October 2026',
                    'period_start': date(2026, 10, 1),
                    'period_end': date(2026, 10, 31),
                    'days_in_month': 31,
                    'status': 'FINALIZED',
                    'prepared_by_name': 'OSS Administrator',
                    'total_employees': len(guard_objs),
                }
            )
            sal_sheet.lines.all().delete()
            total_gross = Decimal('0.00')
            for s_idx, (emp, desig, sal) in enumerate(guard_objs, 1):
                basic_dec = Decimal(str(sal))
                total_gross += basic_dec
                SalarySheetLine.objects.create(
                    company=company,
                    salary_sheet=sal_sheet,
                    employee=emp,
                    serial_no=s_idx,
                    oss_code=emp.employee_code,
                    employee_name=f"{emp.first_name} {emp.last_name}",
                    designation_name=desig.name,
                    department_name='Security Operations',
                    basic_salary=basic_dec,
                    food_allowance=Decimal('0.00'),
                    total_salary=basic_dec,
                    total_shifts=31,
                    paid_shifts=Decimal('31.00'),
                    overtime_shifts=Decimal('0.00'),
                    prorated_salary=basic_dec,
                    gross_salary_payable=basic_dec,
                    net_salary_payable=basic_dec,
                    mode_of_payment='Bank Transfer'
                )
            sal_sheet.total_gross_payable = total_gross
            sal_sheet.total_basic_salary = total_gross
            sal_sheet.total_salary = total_gross
            sal_sheet.save()
            self.stdout.write(self.style.SUCCESS(f"   SalarySheet SS-202610-1 created with {len(guard_objs)} employee lines."))

            # 16. Stores, Inventory & Armory
            self.stdout.write("13. Seeding Stores & Inventory items...")
            wh, _ = Warehouse.objects.get_or_create(
                company=company,
                name='Main Armory & Central Store',
                defaults={'code': 'ARMORY-01', 'address': 'Central Depot, Karachi'}
            )
            store_prof, _ = SecurityStoreProfile.objects.get_or_create(
                company=company,
                warehouse=wh,
                defaults={'store_type': 'CENTRAL', 'is_armory': True}
            )

            cat_uni, _ = Category.objects.get_or_create(company=company, name='Uniform')
            cat_wpn, _ = Category.objects.get_or_create(company=company, name='Weapons & Ammunition')
            cat_eqp, _ = Category.objects.get_or_create(company=company, name='Other Security Equipment')

            store_items = [
                ('ITM-933143', 'Belt', cat_uni, 'Bulk', 42),
                ('ITM-3802D4', 'Cap', cat_uni, 'Bulk', 320),
                ('ITM-94EFC0', 'FC Uniform', cat_uni, 'Bulk', 11),
                ('ITM-526D4E', 'Jacket', cat_uni, 'Bulk', 22),
                ('ITM-FC1BDA', 'Pistol Pouch', cat_eqp, 'Bulk', 32),
                ('ITM-7711AA', '9mm Beretta Pistol', cat_wpn, 'Serialized', 5),
                ('ITM-8822BB', '12 Gauge Shotgun', cat_wpn, 'Serialized', 8),
                ('ITM-9933CC', 'Walkie Talkie (Motorola)', cat_eqp, 'Serialized', 15),
            ]

            for code, name, cat, i_type, qty in store_items:
                item, _ = Item.objects.get_or_create(
                    company=company,
                    item_code=code,
                    defaults={
                        'name': name,
                        'category': cat,
                        'item_type': 'INVENTORY',
                        'track_inventory': True,
                        'track_serial_number': (i_type == 'Serialized'),
                        'is_active': True,
                    }
                )
                SecurityItemProfile.objects.get_or_create(
                    company=company,
                    item=item,
                    defaults={
                        'security_category': 'WEAPON' if 'Pistol' in name or 'Shotgun' in name else ('UNIFORM' if cat == cat_uni else 'EQUIPMENT'),
                        'is_controlled': ('Pistol' in name or 'Shotgun' in name)
                    }
                )
                bal, _ = InventoryBalance.objects.get_or_create(
                    company=company,
                    item=item,
                    warehouse=wh,
                    defaults={'quantity': Decimal(str(qty))}
                )
                bal.quantity = Decimal(str(qty))
                bal.save()

            self.stdout.write(self.style.SUCCESS(f"   Seeded {len(store_items)} store & armory items."))

            # 17. Vendors
            self.stdout.write("14. Seeding Vendors & Suppliers...")
            vendors = [
                ('Al-Madina Uniforms Suppliers', '03001234567', 'Karachi Saddar Uniform Market'),
                ('Target Defense & Tactical Gear', '03219876543', 'Rawalpindi Saddar Armory Lane'),
                ('Pak Tactical & Security Solutions', '03335554443', 'Lahore Defense Commercial Area'),
            ]
            for v_idx, (v_name, v_phone, v_addr) in enumerate(vendors, 1):
                Vendor.objects.get_or_create(
                    company=company,
                    name=v_name,
                    defaults={'phone': v_phone, 'address': v_addr, 'status': 'ACTIVE', 'code': f"VND-{v_idx:03d}"}
                )

        self.stdout.write(self.style.NOTICE("=================================================="))
        self.stdout.write(self.style.SUCCESS("LOCAL DEMO DATA SEEDED SUCCESSFULLY!"))
        self.stdout.write(self.style.NOTICE("=================================================="))
        self.stdout.write(self.style.SUCCESS("LOGIN CREDENTIALS FOR TESTING:"))
        self.stdout.write(self.style.SUCCESS("--------------------------------------------------"))
        self.stdout.write(self.style.SUCCESS("Company:       One Security (PVT LTD)"))
        self.stdout.write(self.style.SUCCESS("SuperAdmin:    Username: oss_admin   | Password: password123"))
        self.stdout.write(self.style.SUCCESS("Manager:       Username: oss_manager | Password: password123"))
        self.stdout.write(self.style.SUCCESS("Backup Admin:  Username: Zorvex      | Password: password123"))
        self.stdout.write(self.style.SUCCESS("--------------------------------------------------"))
