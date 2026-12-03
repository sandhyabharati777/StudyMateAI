const TOKEN_KEY = 'studymate_token';
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');

export function buildApiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(buildApiUrl(path), { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || errBody.message || detail;
    } catch {
      // ignore parse failure
    }
    throw new ApiError(detail, res.status);
  }
  if (res.status === 204) {
    return {} as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: 'POST',
      body: body instanceof FormData ? body : JSON.stringify(body ?? {}),
    }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  del: <T>(path: string) => request<T>(path, { method: 'DELETE' }),

  uploadWithProgress: <T>(
    path: string,
    file: File,
    onProgress: (pct: number) => void
  ): Promise<T> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', buildApiUrl(path), true);
      xhr.timeout = 180000;
      const token = getStoredToken();
      if (token) {
        xhr.setRequestHeader('Authorization', `Bearer ${token}`);
      }
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) {
          onProgress(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText));
          } catch {
            reject(new ApiError('Invalid server response.', xhr.status));
          }
        } else {
          let msg = `Upload failed (${xhr.status})`;
          try {
            const parsed = JSON.parse(xhr.responseText);
            msg = parsed.detail || msg;
          } catch {
            if (xhr.status === 413) {
              msg =
                'File exceeds the upload limit (413). When hosted behind Vercel proxy, uploads over 4.5 MB are rejected by the edge proxy; try compressing images or splitting the PDF.';
            } else if (xhr.status === 504) {
              msg = 'Server timed out while extracting this document (504). Try splitting very large documents.';
            }
          }
          reject(new ApiError(msg, xhr.status));
        }
      };
      xhr.ontimeout = () =>
        reject(
          new ApiError(
            'Upload or text extraction timed out after 3 minutes. Please retry or split very large files.',
            408
          )
        );
      xhr.onerror = () =>
        reject(
          new ApiError(
            'Network error during file upload. Check your connection or ensure the file does not exceed proxy limits.',
            0
          )
        );
      const formData = new FormData();
      formData.append('file', file);
      xhr.send(formData);
    });
  },

  downloadFile: async (path: string, fallbackName: string) => {
    const token = getStoredToken();
    const res = await fetch(buildApiUrl(path), {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      let msg = `Export failed (${res.status})`;
      try {
        const err = await res.json();
        msg = err.detail || msg;
      } catch {
        // ignore
      }
      throw new ApiError(msg, res.status);
    }
    const blob = await res.blob();
    const disp = res.headers.get('Content-Disposition') || '';
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackName;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
