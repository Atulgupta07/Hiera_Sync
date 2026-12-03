export class ApiError extends Error {
  constructor(public status: number, public message: string, public data?: any) {
    super(message);
    this.name = 'ApiError';
  }
}

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1';

export const getAuthToken = () => {
  return localStorage.getItem('access_token') || sessionStorage.getItem('access_token');
};

export const setAuthToken = (token: string, rememberMe: boolean = true) => {
  if (rememberMe) {
    localStorage.setItem('access_token', token);
    sessionStorage.removeItem('access_token');
  } else {
    sessionStorage.setItem('access_token', token);
    localStorage.removeItem('access_token');
  }
};

export const removeAuthToken = () => {
  localStorage.removeItem('access_token');
  sessionStorage.removeItem('access_token');
};

interface RequestOptions extends RequestInit {
  data?: any;
}

export const client = async <T>(endpoint: string, options: RequestOptions = {}): Promise<T> => {
  const { data, headers: customHeaders, ...customConfig } = options;
  const token = getAuthToken();

  const isFormData = data instanceof FormData;

  const headers: Record<string, string> = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(customHeaders as Record<string, string>),
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const config: RequestInit = {
    method: data ? 'POST' : 'GET',
    ...customConfig,
    headers,
  };

  if (data) {
    config.body = isFormData ? data : JSON.stringify(data);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${endpoint}`, config);
  } catch (error) {
    // Network errors (e.g. server down, CORS)
    throw new ApiError(0, 'Network Error. Please check your connection.');
  }

  if (response.ok) {
    // Check if the response is empty
    if (response.status === 204) {
      return {} as T;
    }
    const result = await response.json();
    return result as T;
  } else {
    // Handle specific status codes
    if (response.status === 401 && !endpoint.startsWith('/auth/login') && !endpoint.startsWith('/auth/register')) {
      removeAuthToken();
      // We could trigger a global event here or let the AuthContext handle it based on token absence
      window.dispatchEvent(new CustomEvent('unauthorized'));
    }

    const errorData = await response.json().catch(() => null);
    let errorMessage = '';
    if (Array.isArray(errorData?.detail)) {
      errorMessage = errorData.detail
        .map((item: any) => item?.msg || (typeof item === 'string' ? item : 'Invalid input'))
        .join(', ');
    } else if (typeof errorData?.detail === 'string') {
      errorMessage = errorData.detail;
    } else if (typeof errorData?.message === 'string') {
      errorMessage = errorData.message;
    } else if (response.status >= 500) {
      errorMessage = 'Server or database service is temporarily unavailable. Please try again shortly.';
    } else {
      errorMessage = `API Error: ${response.statusText || response.status}`;
    }
    throw new ApiError(response.status, errorMessage, errorData);
  }
};
