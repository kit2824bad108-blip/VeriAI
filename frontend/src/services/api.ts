import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";
import type {
  Application,
  ApplicationDetail,
  AuditEntry,
  ComplianceSummary,
  DocumentDetail,
  DocumentSummary,
  ExtractionSummary,
  Page,
  ReportSummary,
  Review,
  User,
  ValidationSummary,
  Verification,
} from "../types";

const ACCESS_KEY = "veriai.access";
const REFRESH_KEY = "veriai.refresh";

export const tokens = {
  access: () => localStorage.getItem(ACCESS_KEY),
  refresh: () => localStorage.getItem(REFRESH_KEY),
  set(access: string, refresh: string) {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export const api = axios.create({ baseURL: "/api/v1" });

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const access = tokens.access();
  if (access) {
    config.headers.set("Authorization", `Bearer ${access}`);
  }
  return config;
});

let refreshing: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = tokens.refresh();
  if (!refresh) return null;
  try {
    const response = await axios.post("/api/v1/auth/refresh", { refresh_token: refresh });
    const { access_token, refresh_token } = response.data;
    tokens.set(access_token, refresh_token);
    return access_token;
  } catch {
    tokens.clear();
    return null;
  }
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retried?: boolean };
    const status = error.response?.status;
    if (status === 401 && original && !original._retried && !original.url?.includes("/auth/")) {
      original._retried = true;
      refreshing = refreshing ?? refreshAccessToken();
      const access = await refreshing;
      refreshing = null;
      if (access) {
        original.headers.set("Authorization", `Bearer ${access}`);
        return api.request(original);
      }
      window.dispatchEvent(new Event("veriai:logout"));
    }
    return Promise.reject(error);
  },
);

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data as
      | { error?: { message?: string; details?: { fields?: { loc: string; message: string }[] } } }
      | undefined;
    if (payload?.error?.message) {
      const fields = payload.error.details?.fields;
      if (fields?.length) {
        return `${payload.error.message}: ${fields.map((f) => `${f.loc} ${f.message}`).join("; ")}`;
      }
      return payload.error.message;
    }
    if (error.code === "ERR_NETWORK") return "Cannot reach the API. Is the backend running?";
  }
  return error instanceof Error ? error.message : "Unexpected error";
}

export const authApi = {
  async login(email: string, password: string) {
    const { data } = await api.post("/auth/login", { email, password });
    tokens.set(data.access_token, data.refresh_token);
    return data as { access_token: string; refresh_token: string };
  },
  async register(payload: {
    email: string;
    password: string;
    full_name: string;
    institution_name: string;
    institution_code?: string;
    city?: string;
    state?: string;
  }) {
    const { data } = await api.post<User>("/auth/register", payload);
    return data;
  },
  async me() {
    const { data } = await api.get<User>("/users/me");
    return data;
  },
};

export const applicationsApi = {
  async list(params: { page?: number; page_size?: number; status?: string; q?: string } = {}) {
    const { data } = await api.get<Page<Application>>("/applications", { params });
    return data;
  },
  async get(id: number) {
    const { data } = await api.get<ApplicationDetail>(`/applications/${id}`);
    return data;
  },
  async create(payload: { application_type: string; academic_year: string; notes?: string }) {
    const { data } = await api.post<Application>("/applications", payload);
    return data;
  },
  async update(id: number, payload: { notes?: string; academic_year?: string }) {
    const { data } = await api.put<Application>(`/applications/${id}`, payload);
    return data;
  },
  async submit(id: number) {
    const { data } = await api.post<Application>(`/applications/${id}/submit`);
    return data;
  },
  async review(id: number, payload: { decision: string; comments: string; officer_designation?: string }) {
    const { data } = await api.post<Review>(`/applications/${id}/review`, payload);
    return data;
  },
};

export const documentsApi = {
  async upload(applicationId: number, category: string, file: File) {
    const form = new FormData();
    form.append("application_id", String(applicationId));
    form.append("category", category);
    form.append("file", file);
    const { data } = await api.post<{ document: DocumentSummary }>("/documents/upload", form);
    return data.document;
  },
  async list(applicationId: number) {
    const { data } = await api.get<Page<DocumentSummary>>("/documents", {
      params: { application_id: applicationId },
    });
    return data;
  },
  async get(id: number) {
    const { data } = await api.get<DocumentDetail>(`/documents/${id}`);
    return data;
  },
  async remove(id: number) {
    await api.delete(`/documents/${id}`);
  },
  async reprocess(id: number) {
    const { data } = await api.post(`/extraction/${id}`);
    return data;
  },
  async extraction(id: number) {
    const { data } = await api.get<ExtractionSummary>(`/extraction/${id}`);
    return data;
  },
  async verification(id: number) {
    const { data } = await api.get<Verification>(`/documents/${id}/verification`);
    return data;
  },
  async pageBlob(id: number, page: number) {
    const { data } = await api.get(`/documents/${id}/pages/${page}.png`, { responseType: "blob" });
    return URL.createObjectURL(data as Blob);
  },
  async fileUrl(id: number) {
    const { data } = await api.get(`/documents/${id}/file`, { responseType: "blob" });
    return URL.createObjectURL(data as Blob);
  },
};

export const analysisApi = {
  async validation(applicationId: number) {
    const { data } = await api.get<ValidationSummary>(`/validation/${applicationId}`);
    return data;
  },
  async runValidation(applicationId: number) {
    const { data } = await api.post<ValidationSummary>(`/validation/${applicationId}`);
    return data;
  },
  async compliance(applicationId: number) {
    const { data } = await api.get<ComplianceSummary>(`/compliance/${applicationId}`);
    return data;
  },
  async runCompliance(applicationId: number) {
    const { data } = await api.post<ComplianceSummary>(`/compliance/${applicationId}`);
    return data;
  },
  async report(applicationId: number) {
    const { data } = await api.get<ReportSummary>(`/reports/${applicationId}`);
    return data;
  },
  async generateReport(applicationId: number) {
    const { data } = await api.post<ReportSummary>(`/reports/${applicationId}/generate`);
    return data;
  },
  async reportBlob(applicationId: number) {
    const { data } = await api.get(`/reports/${applicationId}/file`, { responseType: "blob" });
    return URL.createObjectURL(data as Blob);
  },
  async audit(applicationId: number) {
    const { data } = await api.get<Page<AuditEntry>>(`/audit/${applicationId}`);
    return data;
  },
};
