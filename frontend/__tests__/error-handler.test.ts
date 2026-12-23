/**
 * Tests for error handler utilities.
 */

import { ErrorHandler, AppError } from '@/lib/error-handler';

describe('ErrorHandler', () => {
  describe('parseError', () => {
    it('should parse API error response', () => {
      const error = {
        response: {
          data: {
            error: {
              code: 'VALIDATION_ERROR',
              message: 'Invalid input',
              details: { field: 'email' },
            },
          },
        },
      };

      const result = ErrorHandler.parseError(error);
      expect(result.code).toBe('VALIDATION_ERROR');
      expect(result.message).toBe('Invalid input');
      expect(result.details).toEqual({ field: 'email' });
    });

    it('should parse an RFC 7807 problem response', () => {
      const result = ErrorHandler.parseError({
        response: {
          headers: { 'retry-after': '30' },
          data: { title: 'Rate Limited', status: 429, detail: 'Slow down', code: 'RATE_LIMITED' },
        },
      });

      expect(result.code).toBe('RATE_LIMITED');
      expect(result.message).toBe('Slow down');
      expect(result.retry_after).toBe(30);
    });

    it('should parse network error', () => {
      const error = {
        message: 'Network request failed',
      };

      const result = ErrorHandler.parseError(error);
      expect(result.code).toBe('NETWORK_ERROR');
      expect(result.message).toBe('Network request failed');
    });

    it('should handle unknown error', () => {
      const error = {};

      const result = ErrorHandler.parseError(error);
      expect(result.code).toBe('UNKNOWN_ERROR');
      expect(result.message).toBe('An unexpected error occurred');
    });
  });

  describe('getUserMessage', () => {
    it('should return user-friendly message for known errors', () => {
      const error: AppError = {
        code: 'VALIDATION_ERROR',
        message: 'Validation failed',
      };

      const message = ErrorHandler.getUserMessage(error);
      expect(message).toBe('Please check your input and try again.');
    });

    it('should return original message for unknown errors', () => {
      const error: AppError = {
        code: 'CUSTOM_ERROR',
        message: 'Custom error message',
      };

      const message = ErrorHandler.getUserMessage(error);
      expect(message).toBe('Custom error message');
    });
  });

  describe('isRetryable', () => {
    it('should identify retryable errors', () => {
      const error: AppError = {
        code: 'NETWORK_ERROR',
        message: 'Network failed',
      };

      expect(ErrorHandler.isRetryable(error)).toBe(true);
    });

    it('should identify non-retryable errors', () => {
      const error: AppError = {
        code: 'VALIDATION_ERROR',
        message: 'Invalid input',
      };

      expect(ErrorHandler.isRetryable(error)).toBe(false);
    });
  });

  describe('getRetryDelay', () => {
    it('should use retry_after if provided', () => {
      const error: AppError = {
        code: 'RATE_LIMITED',
        message: 'Rate limited',
        retry_after: 60,
      };

      const delay = ErrorHandler.getRetryDelay(error, 1);
      expect(delay).toBe(60000); // 60 seconds in milliseconds
    });

    it('should use exponential backoff', () => {
      const error: AppError = {
        code: 'NETWORK_ERROR',
        message: 'Network failed',
      };

      const delay1 = ErrorHandler.getRetryDelay(error, 1);
      const delay2 = ErrorHandler.getRetryDelay(error, 2);
      const delay3 = ErrorHandler.getRetryDelay(error, 3);

      expect(delay2).toBeGreaterThan(delay1);
      expect(delay3).toBeGreaterThan(delay2);
      expect(delay3).toBeLessThanOrEqual(30000); // Max 30s
    });
  });
});

