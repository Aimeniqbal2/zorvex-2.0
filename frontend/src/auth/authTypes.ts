export interface AuthUser {
    user_id?: string | number;
    username?: string;
    email?: string;
    full_name?: string;
    role?: string;
    company_role_code?: string | null;
    company_role_name?: string | null;
    company_id?: string;
    company_name?: string;
    company_logo?: string | null;
    business_type?: string | null;
    exp?: number;
    iat?: number;
    permissions?: string[];
    capabilities?: string[];
    is_superuser?: boolean;
}

export interface AuthState {
    isAuthenticated: boolean;
    accessToken: string | null;
    user: AuthUser | null;
    loading: boolean;
    setAuth: (token: string) => void;
    clearAuth: () => void;
    initialize: () => void;
}
