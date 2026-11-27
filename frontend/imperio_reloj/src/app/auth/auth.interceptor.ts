import { HttpContextToken, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { isPlatformBrowser } from '@angular/common';
import { inject, PLATFORM_ID } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';

import { AuthService } from './auth.service';

const tokenRefreshAttempted = new HttpContextToken<boolean>(() => false);

export const authInterceptor: HttpInterceptorFn = (request, next) => {
  const platformId = inject(PLATFORM_ID);
  if (!isPlatformBrowser(platformId)) return next(request);

  const token = localStorage.getItem('access_token');
  if (!token || request.url.includes('/api/login/') || request.url.includes('/api/token/refresh/')) return next(request);

  const authService = inject(AuthService);
  return next(request.clone({ setHeaders: { Authorization: `Bearer ${token}` } })).pipe(
    catchError((error: unknown) => {
      if (!(error instanceof HttpErrorResponse) || error.status !== 401) return throwError(() => error);
      if (request.context.get(tokenRefreshAttempted)) {
        authService.cerrarSesion();
        return throwError(() => error);
      }

      return authService.renovarAccessToken().pipe(
        switchMap((respuesta) => {
          return next(request.clone({
            context: request.context.set(tokenRefreshAttempted, true),
            setHeaders: { Authorization: `Bearer ${respuesta.access}` },
          }));
        }),
        catchError((refreshError: unknown) => {
          authService.cerrarSesion();
          return throwError(() => refreshError);
        }),
      );
    }),
  );
};
