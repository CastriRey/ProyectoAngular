import { HttpClient } from '@angular/common/http';
import { inject, Injectable, PLATFORM_ID } from '@angular/core';
import { DOCUMENT, isPlatformBrowser } from '@angular/common';
import { Router } from '@angular/router';
import { Observable, finalize, shareReplay, tap, throwError } from 'rxjs';

import { LoginRequest, LoginResponse, TokenRefreshResponse } from './auth.types';
import { PermissionService } from './permission.service';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);
  private readonly platformId = inject(PLATFORM_ID);
  private readonly document = inject(DOCUMENT);
  private readonly permissionService = inject(PermissionService);
  private readonly loginUrl = 'http://127.0.0.1:8000/api/login/';
  private readonly refreshUrl = 'http://127.0.0.1:8000/api/token/refresh/';
  private readonly inactivityLimit = 10 * 60 * 1000;
  private readonly refreshAfter = 4 * 60 * 1000;
  private readonly activityStorageInterval = 1_000;
  private inactivityTimer: number | undefined;
  private lastActivityAt = 0;
  private lastActivityWrite = 0;
  private lastTokenRefreshAt = 0;
  private refreshRequest: Observable<TokenRefreshResponse> | null = null;

  constructor() {
    if (!isPlatformBrowser(this.platformId)) return;

    this.lastActivityAt = this.readTimestamp('last_activity');
    this.lastActivityWrite = this.lastActivityAt;
    this.lastTokenRefreshAt = this.readTimestamp('last_token_refresh');
    ['click', 'keydown', 'pointerdown', 'pointermove', 'scroll', 'wheel', 'touchstart'].forEach((eventName) => {
      this.document.addEventListener(eventName, () => this.registerActivity(), { passive: true });
    });
    if (localStorage.getItem('access_token')) this.scheduleInactivityCheck();
  }

  // Envía las credenciales y guarda los tokens cuando Django responde correctamente.
  iniciarSesion(datos: LoginRequest): Observable<LoginResponse> {
    return this.http.post<LoginResponse>(this.loginUrl, datos).pipe(
      tap((respuesta) => {
        // Durante SSR no existe localStorage; solo guardamos sesión en el navegador.
        if (isPlatformBrowser(this.platformId)) {
          localStorage.setItem('access_token', respuesta.access);
          localStorage.setItem('refresh_token', respuesta.refresh);
          localStorage.setItem('user_id', String(respuesta.empleado.id));
          localStorage.setItem('user_name', respuesta.empleado.nombre);
          localStorage.setItem('user_primer_apellido', respuesta.empleado.primer_apellido);
          localStorage.setItem('user_correo', respuesta.empleado.correo);
          localStorage.setItem('user_perfil', String(respuesta.empleado.perfil));
          const now = Date.now();
          localStorage.setItem('last_activity', String(now));
          localStorage.setItem('last_token_refresh', String(now));
          this.lastActivityAt = now;
          this.lastActivityWrite = now;
          this.lastTokenRefreshAt = now;
          this.scheduleInactivityCheck();
        }
      }),
    );
  }

  renovarAccessToken(): Observable<TokenRefreshResponse> {
    if (!isPlatformBrowser(this.platformId)) {
      return throwError(() => new Error('La renovación de sesión requiere un navegador.'));
    }

    const refresh = localStorage.getItem('refresh_token');
    if (!refresh) return throwError(() => new Error('No hay un token de renovación disponible.'));
    if (this.refreshRequest) return this.refreshRequest;

    const request = this.http.post<TokenRefreshResponse>(this.refreshUrl, { refresh }).pipe(
      tap((respuesta) => {
        const lastActivity = Math.max(this.lastActivityAt, this.readTimestamp('last_activity'));
        if (
          !localStorage.getItem('access_token') ||
          !lastActivity ||
          Date.now() - lastActivity >= this.inactivityLimit
        ) {
          this.cerrarSesion();
          return;
        }

        const now = Date.now();
        localStorage.setItem('access_token', respuesta.access);
        if (respuesta.refresh) localStorage.setItem('refresh_token', respuesta.refresh);
        localStorage.setItem('last_token_refresh', String(now));
        this.lastTokenRefreshAt = now;
      }),
      finalize(() => { this.refreshRequest = null; }),
      shareReplay({ bufferSize: 1, refCount: false }),
    );
    this.refreshRequest = request;
    return request;
  }

  // El guard usa este método para saber si existe una sesión local.
  estaAutenticado(): boolean {
    // En el servidor dejamos renderizar la ruta; el guard se vuelve a evaluar en el navegador.
    if (!isPlatformBrowser(this.platformId)) return true;
    if (!localStorage.getItem('access_token')) return false;

    const lastActivity = Math.max(this.lastActivityAt, this.readTimestamp('last_activity'));
    if (!lastActivity || Date.now() - lastActivity >= this.inactivityLimit) {
      this.cerrarSesion();
      return false;
    }
    return true;
  }

  obtenerNombreUsuario(): string {
    if (!isPlatformBrowser(this.platformId)) {
      return 'usuario';
    }

    // El nav muestra los dos datos que se guardaron al iniciar sesión.
    const nombre = localStorage.getItem('user_name') ?? '';
    const primerApellido = localStorage.getItem('user_primer_apellido') ?? '';
    return `${nombre} ${primerApellido}`.trim() || 'usuario';
  }

  obtenerIdUsuario(): number | null {
    if (!isPlatformBrowser(this.platformId)) return null;
    const id = Number(localStorage.getItem('user_id'));
    return Number.isInteger(id) && id > 0 ? id : null;
  }

  cerrarSesion(): void {
    if (isPlatformBrowser(this.platformId)) {
      if (this.inactivityTimer !== undefined) window.clearTimeout(this.inactivityTimer);
      this.inactivityTimer = undefined;
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_id');
      localStorage.removeItem('user_name');
      localStorage.removeItem('user_primer_apellido');
      localStorage.removeItem('user_correo');
      localStorage.removeItem('user_perfil');
      localStorage.removeItem('last_activity');
      localStorage.removeItem('last_token_refresh');
    }
    this.lastActivityAt = 0;
    this.lastActivityWrite = 0;
    this.lastTokenRefreshAt = 0;
    this.refreshRequest = null;
    this.permissionService.limpiar();
    void this.router.navigate(['/login']);
  }

  private registerActivity(): void {
    if (!localStorage.getItem('access_token')) return;

    const now = Date.now();
    const lastActivity = Math.max(this.lastActivityAt, this.readTimestamp('last_activity'));
    if (!lastActivity || now - lastActivity >= this.inactivityLimit) {
      this.cerrarSesion();
      return;
    }

    this.lastActivityAt = now;
    if (now - this.lastActivityWrite >= this.activityStorageInterval) {
      localStorage.setItem('last_activity', String(now));
      this.lastActivityWrite = now;
    }
    this.scheduleInactivityCheck();

    if (now - this.lastTokenRefreshAt >= this.refreshAfter && !this.refreshRequest) {
      this.renovarAccessToken().subscribe({ error: () => this.cerrarSesion() });
    }
  }

  private scheduleInactivityCheck(): void {
    if (!isPlatformBrowser(this.platformId) || !localStorage.getItem('access_token')) return;
    if (this.inactivityTimer !== undefined) window.clearTimeout(this.inactivityTimer);

    const lastActivity = Math.max(this.lastActivityAt, this.readTimestamp('last_activity'));
    const remaining = this.inactivityLimit - (Date.now() - lastActivity);
    if (!lastActivity || remaining <= 0) {
      this.cerrarSesion();
      return;
    }
    this.inactivityTimer = window.setTimeout(() => this.verifyInactivity(), remaining);
  }

  private verifyInactivity(): void {
    if (!localStorage.getItem('access_token')) return;
    const lastActivity = Math.max(this.lastActivityAt, this.readTimestamp('last_activity'));
    if (!lastActivity || Date.now() - lastActivity >= this.inactivityLimit) {
      this.cerrarSesion();
      return;
    }
    this.scheduleInactivityCheck();
  }

  private readTimestamp(key: string): number {
    const timestamp = Number(localStorage.getItem(key));
    return Number.isFinite(timestamp) ? timestamp : 0;
  }
}
