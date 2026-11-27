import { Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { apiErrorMessage, formValidationMessage } from '../shared/form-errors';
import { PermissionService } from '../auth/permission.service';

import { Empleado } from '../empleados/empleado';
import { NavComponent } from '../shared/nav/nav.component';
import { EstadoServicioOption, RelojCliente, Servicio, TipoServicioOption } from './servicio';
import { ServiciosService } from './servicios.service';

@Component({
  selector: 'app-servicios-page',
  imports: [NavComponent, ReactiveFormsModule, DatePipe, RouterLink],
  templateUrl: './servicios-page.html',
  styleUrl: './servicios-page.css',
})
export class ServiciosPage {
  private readonly service = inject(ServiciosService);
  private readonly formBuilder = inject(FormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  protected readonly permissionService = inject(PermissionService);

  protected readonly servicios = signal<Servicio[]>([]);
  protected readonly empleados = signal<Empleado[]>([]);
  protected readonly tipos = signal<TipoServicioOption[]>([]);
  protected readonly estados = signal<EstadoServicioOption[]>([]);
  protected readonly relojes = signal<RelojCliente[]>([]);
  protected readonly cargando = signal(true);
  protected readonly guardando = signal(false);
  protected readonly formularioVisible = signal(false);
  protected readonly editandoId = signal<number | null>(null);
  protected readonly error = signal('');
  protected readonly busqueda = signal('');
  protected readonly finalizados = signal(false);
  protected readonly busquedaReloj = signal('');
  protected readonly mostrarRelojes = signal(false);
  protected readonly serviciosFiltrados = computed(() => {
    const texto = this.busqueda().trim().toLowerCase();
    return this.servicios().filter((servicio) => !texto || `${servicio.codigo_servicio} ${servicio.cliente_id ?? ''} ${servicio.factura_venta_id ?? ''} ${servicio.tecnico_nombre ?? ''} ${servicio.cliente_nombre ?? ''} ${servicio.tipo_servicio_nombre ?? ''} ${servicio.estado_servicio_nombre ?? ''} ${servicio.reloj_cliente_nombre ?? ''} ${servicio.descripcion_falla}`.toLowerCase().includes(texto));
  });
  protected readonly form = this.formBuilder.nonNullable.group({
    codigo_servicio: [0],
    codigo_tecnico: [0, [Validators.required, Validators.min(1)]],
    codigo_tipo_servicio: [0, [Validators.required, Validators.min(1)]],
    codigo_estado_servicio: [0, [Validators.required, Validators.min(1)]],
    codigo_reloj_cliente: [0, [Validators.required, Validators.min(1)]],
    fecha_servicio: ['', Validators.required],
    descripcion_falla: ['', Validators.required],
  });

  constructor() {
    const urlPaths = this.route.snapshot.url.map((segment) => segment.path);
    this.finalizados.set(urlPaths.includes('finalizados'));
    const id = this.route.snapshot.paramMap.get('id');
    if (urlPaths.includes('nuevo')) this.nuevo();
    if (id) this.editandoId.set(Number(id));
    this.cargarDatos();
  }

  protected cargarDatos(): void {
    this.cargando.set(true);
    this.error.set('');
    forkJoin({
      servicios: this.service.obtenerServicios(),
      empleados: this.service.obtenerEmpleados(),
      tipos: this.service.obtenerTipos(),
      estados: this.service.obtenerEstados(),
      relojes: this.service.obtenerRelojes(),
    }).subscribe({
      next: (datos) => {
        this.empleados.set(datos.empleados);
        this.tipos.set(datos.tipos);
        this.estados.set(datos.estados);
        this.relojes.set(datos.relojes);

        const id = this.editandoId();
        if (id !== null) {
          const servicio = datos.servicios.find((item) => item.codigo_servicio === id);
          if (!servicio) {
            this.editandoId.set(null);
            this.error.set('No se encontró el servicio solicitado.');
          } else if (this.esEntregado(servicio)) {
            this.editandoId.set(null);
            this.finalizados.set(true);
            this.error.set('No se puede modificar un servicio que ya fue entregado.');
            void this.router.navigate(['/servicios/finalizados'], { replaceUrl: true });
          } else {
            this.cargarEnFormulario(servicio);
            this.formularioVisible.set(true);
          }
        }

        const servicios = datos.servicios.filter((servicio) => {
          const estado = servicio.estado_servicio_nombre?.toLowerCase() ?? '';
          return this.finalizados()
            ? estado.includes('final') || estado.includes('entreg')
            : !estado.includes('entreg');
        });
        this.servicios.set(servicios);
        this.cargando.set(false);
      },
      error: () => { this.error.set('No se pudieron cargar los servicios y sus opciones.'); this.cargando.set(false); },
    });
  }

  protected actualizarBusqueda(event: Event): void { this.busqueda.set((event.target as HTMLInputElement).value); }
  protected relojesCoincidentes(): RelojCliente[] {
    const texto = this.busquedaReloj().trim().toLowerCase();
    const relojes = texto
      ? this.relojes().filter((reloj) => `${reloj.codigo_reloj_cliente} ${reloj.codigo_cliente} ${reloj.marca_nombre ?? ''} ${reloj.modelo} ${reloj.cliente_nombre ?? ''}`.toLowerCase().includes(texto))
      : this.relojes();
    return relojes.slice(0, 10);
  }
  protected actualizarBusquedaReloj(event: Event): void {
    const texto = (event.target as HTMLInputElement).value;
    this.busquedaReloj.set(texto);
    this.mostrarRelojes.set(true);
    this.form.controls.codigo_reloj_cliente.setValue(0);
  }
  protected seleccionarReloj(reloj: RelojCliente): void {
    this.form.controls.codigo_reloj_cliente.setValue(reloj.codigo_reloj_cliente);
    this.busquedaReloj.set(this.etiquetaReloj(reloj));
    this.mostrarRelojes.set(false);
  }
  protected cerrarDropdownReloj(event: FocusEvent): void {
    const wrapper = event.currentTarget as HTMLElement;
    const target = event.relatedTarget as Node | null;
    if (!target || !wrapper.contains(target)) this.mostrarRelojes.set(false);
  }
  protected etiquetaReloj(reloj: RelojCliente): string {
    return `${reloj.codigo_reloj_cliente} - ${reloj.marca_nombre || 'Marca'} ${reloj.modelo} (Cliente #${reloj.codigo_cliente} - ${reloj.cliente_nombre || 'Cliente'})`;
  }
  protected nuevo(): void { this.editandoId.set(null); this.busquedaReloj.set(''); this.mostrarRelojes.set(false); this.form.reset({ codigo_servicio: 0, codigo_tecnico: 0, codigo_tipo_servicio: 0, codigo_estado_servicio: 0, codigo_reloj_cliente: 0, fecha_servicio: new Date().toISOString().slice(0, 16), descripcion_falla: '' }); this.formularioVisible.set(true); void this.router.navigate(['/servicios/nuevo']); }
  protected editar(servicio: Servicio): void {
    if (this.esEntregado(servicio)) {
      this.error.set('No se puede modificar un servicio que ya fue entregado.');
      return;
    }
    this.editandoId.set(servicio.codigo_servicio);
    this.cargarEnFormulario(servicio);
    this.formularioVisible.set(true);
    void this.router.navigate(['/servicios', servicio.codigo_servicio, 'editar']);
  }
  protected esEntregado(servicio: Servicio): boolean {
    return servicio.estado_servicio_nombre?.toLowerCase().includes('entreg') ?? false;
  }
  private cargarEnFormulario(servicio: Servicio): void {
    const reloj = this.relojes().find((item) => item.codigo_reloj_cliente === servicio.codigo_reloj_cliente);
    this.busquedaReloj.set(reloj ? this.etiquetaReloj(reloj) : servicio.reloj_cliente_nombre ?? '');
    this.mostrarRelojes.set(false);
    this.form.patchValue({
      ...servicio,
      fecha_servicio: servicio.fecha_servicio ? servicio.fecha_servicio.slice(0, 16) : '',
    });
  }
  protected guardar(): void {
    if (this.form.invalid) { this.form.markAllAsTouched(); this.error.set(formValidationMessage(this.form)); return; }
    this.guardando.set(true);
    const formulario = this.form.getRawValue();
    const datos = {
      codigo_tecnico: formulario.codigo_tecnico,
      codigo_tipo_servicio: formulario.codigo_tipo_servicio,
      codigo_estado_servicio: formulario.codigo_estado_servicio,
      codigo_reloj_cliente: formulario.codigo_reloj_cliente,
      fecha_servicio: formulario.fecha_servicio,
      descripcion_falla: formulario.descripcion_falla,
    };
    const request = this.editandoId() === null ? this.service.crearServicio(datos) : this.service.actualizarServicio(this.editandoId()!, datos);
    request.subscribe({ next: () => this.cancelar(), error: (respuesta) => { this.error.set(apiErrorMessage(respuesta.error, 'No se pudo guardar el servicio.')); this.guardando.set(false); } });
  }
  protected eliminar(servicio: Servicio): void { if (!confirm(`¿Eliminar el servicio #${servicio.codigo_servicio}?`)) return; this.service.eliminarServicio(servicio.codigo_servicio).subscribe({ next: () => this.cargarDatos(), error: () => this.error.set('No se pudo eliminar el servicio.') }); }
  protected cancelar(): void { this.formularioVisible.set(false); this.editandoId.set(null); this.guardando.set(false); void this.router.navigate([this.finalizados() ? '/servicios/finalizados' : '/servicios']); this.cargarDatos(); }
}
