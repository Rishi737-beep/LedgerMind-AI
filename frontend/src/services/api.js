import axios from "axios";

const baseURL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const api = axios.create({ baseURL, timeout: 120000 });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("lm_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem("lm_token");
      if (window.location.pathname !== "/login") window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

export function apiErrorMessage(error, fallback = "Something went wrong. Please try again.") {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  if (error?.response?.data?.message) return error.response.data.message;
  if (error?.code === "ERR_NETWORK") {
    return "Cannot reach the backend at " + baseURL + ". Start it with: uvicorn app.main:app --reload --port 8000";
  }
  return fallback;
}

export async function downloadFile(url, filename) {
  const response = await api.get(url, { responseType: "blob" });
  const blobUrl = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
}

export const authApi = {
  register: (data) => api.post("/auth/register", data).then((r) => r.data),
  login: (data) => api.post("/auth/login", data).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data),
  updateProfile: (data) => api.patch("/auth/me", data).then((r) => r.data),
  changePassword: (data) => api.post("/auth/me/password", data).then((r) => r.data),
};

export const categoriesApi = {
  list: () => api.get("/categories").then((r) => r.data),
  create: (data) => api.post("/categories", data).then((r) => r.data),
  update: (id, data) => api.patch(`/categories/${id}`, data).then((r) => r.data),
  remove: (id) => api.delete(`/categories/${id}`).then((r) => r.data),
};

export const transactionsApi = {
  list: (params) => api.get("/transactions", { params }).then((r) => r.data),
  create: (data) => api.post("/transactions", data).then((r) => r.data),
  update: (id, data) => api.patch(`/transactions/${id}`, data).then((r) => r.data),
  confirm: (id) => api.post(`/transactions/${id}/confirm`).then((r) => r.data),
  remove: (id) => api.delete(`/transactions/${id}`).then((r) => r.data),
  suggest: (data) => api.post("/transactions/categorize/suggest", data).then((r) => r.data),
};

export const dashboardApi = {
  get: () => api.get("/dashboard").then((r) => r.data),
};

export const documentsApi = {
  list: (params) => api.get("/documents", { params }).then((r) => r.data),
  get: (id) => api.get(`/documents/${id}`).then((r) => r.data),
  upload: (formData, onProgress) =>
    api.post("/documents", formData, {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: onProgress,
    }).then((r) => r.data),
  update: (id, data) => api.patch(`/documents/${id}`, data).then((r) => r.data),
  approve: (id) => api.post(`/documents/${id}/approve`).then((r) => r.data),
  reprocess: (id) => api.post(`/documents/${id}/reprocess`).then((r) => r.data),
  remove: (id) => api.delete(`/documents/${id}`).then((r) => r.data),
  previewUrl: async (id) => {
    const response = await api.get(`/documents/${id}/preview`, { responseType: "blob" });
    return window.URL.createObjectURL(response.data);
  },
};

export const statementsApi = {
  importFile: (formData) =>
    api.post("/imports/bank-statement", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }).then((r) => r.data),
  reconciliation: () => api.get("/statements/reconciliation").then((r) => r.data),
  match: (data) => api.post("/statements/match", data).then((r) => r.data),
};

export const assistantApi = {
  chat: (message) => api.post("/assistant/chat", { message }).then((r) => r.data),
};

export const reportsApi = {
  monthly: (month) => api.get("/reports/monthly", { params: { month } }).then((r) => r.data),
};

export const systemApi = {
  info: () => api.get("/system/info").then((r) => r.data),
  retrain: () => api.post("/ml/retrain").then((r) => r.data),
  modelInfo: () => api.get("/ml/model-info").then((r) => r.data),
};

export default api;
