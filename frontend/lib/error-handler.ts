/**
 * Enhanced error handling utilities for frontend.
 */

export interface AppError {
  code: string;
  message: string;
  details?: Record<string, any>;
  retry_after?: number;
}

export class ErrorHandler {
  /**
   * Parse error from API response.
   */
  static parseError(error: any): AppError {
    if (error?.response?.data?.error) {
      const apiError = error.response.data.error;
      return {
        code: apiError.code || 'UNKNOWN_ERROR',
        message: apiError.message || 'An error occurred',
        details: apiError.details,
        retry_after: apiError.retry_after,
      };
    }

    // RFC 7807 problem details, the format the API returns
    if (error?.response?.data?.detail) {
      const problem = error.response.data;
      const retryAfter = Number(error.response.headers?.['retry-after']);
      return {
        code: problem.code || 'API_ERROR',
        message: problem.detail,
        details: problem.errors,
        retry_after: retryAfter || undefined,
      };
    }

    if (error?.response?.data?.message) {
      return {
        code: 'API_ERROR',
        message: error.response.data.message,
      };
    }

    if (error?.message) {
      return {
        code: 'NETWORK_ERROR',
        message: error.message,
      };
    }

    return {
      code: 'UNKNOWN_ERROR',
      message: 'An unexpected error occurred',
    };
  }

  /**
   * Get user-friendly error message.
   */
  static getUserMessage(error: AppError): string {
    const errorMessages: Record<string, string> = {
      VALIDATION_ERROR: 'Please check your input and try again.',
      UNAUTHORIZED: 'Please log in to continue.',
      FORBIDDEN: "You don't have permission to perform this action.",
      NOT_FOUND: 'The requested resource was not found.',
      RATE_LIMITED: `Too many requests. Please try again in ${error.retry_after || 60} seconds.`,
      SERVICE_UNAVAILABLE: 'Service is temporarily unavailable. Please try again later.',
      NETWORK_ERROR: 'Network error. Please check your connection.',
      INTERNAL_ERROR: 'An internal error occurred. Please try again later.',
    };

    return errorMessages[error.code] || error.message || 'An error occurred';
  }

  /**
   * Check if error is retryable.
   */
  static isRetryable(error: AppError): boolean {
    const retryableCodes = [
      'NETWORK_ERROR',
      'SERVICE_UNAVAILABLE',
      'INTERNAL_ERROR',
    ];
    return retryableCodes.includes(error.code);
  }

  /**
   * Get retry delay in milliseconds.
   */
  static getRetryDelay(error: AppError, attempt: number): number {
    if (error.retry_after) {
      return error.retry_after * 1000;
    }
    // Exponential backoff: 1s, 2s, 4s, 8s, max 30s
    return Math.min(1000 * Math.pow(2, attempt), 30000);
  }
}

