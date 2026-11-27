import { Component, computed, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { forkJoin } from 'rxjs';

import { NavComponent } from '../shared/nav/nav.component';
import { MarcaOption, Producto, TipoProductoOption } from './producto';
import { ProductosService } from './productos.service';
import { apiErrorMessage, formValidationMessage } from '../shared/form-errors';
import { PermissionService } from '../auth/permission.service';

@Component({
  selector: 'app-productos-page',
  imports: [NavComponent, ReactiveFormsModule, DecimalPipe],
  templateUrl: './productos-page.html',
  styleUrl: './productos-page.css',
})
export class ProductosPage {
  private readonly service = inject(ProductosService);
  private readonly formBuilder = inject(FormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  protected readonly permissionService = inject(PermissionService);

  protected readonly productos = signal<Producto[]>([]);
  protected readonly marcas = signal<MarcaOption[]>([]);
  protected readonly tiposProducto = signal<TipoProductoOption[]>([]);
  protected readonly cargando = signal(true);
  protected readonly guardando = signal(false);
  protected readonly formularioVisible = signal(false);
  protected readonly editandoId = signal<number | null>(null);
  protected readonly error = signal('');
  protected readonly busqueda = signal('');
  protected readonly productosFiltrados = computed(() => {
    const texto = this.busqueda().trim().toLowerCase();
    if (!texto) return this.productos();
    return this.productos().filter((producto) => `${producto.codigo_producto} ${producto.nombre_producto} ${producto.modelo_producto ?? ''} ${producto.marca_nombre ?? ''} ${producto.tipo_producto_nombre ?? ''}`.toLowerCase().includes(texto));
  });
  protected readonly form = this.formBuilder.nonNullable.group({
    codigo_producto: [0],
    nombre_producto: ['', Validators.required],
    codigo_marca: [0, [Validators.required, Validators.min(1)]],
    codigo_tipo_producto: [0, [Validators.required, Validators.min(1)]],
    modelo_producto: [''],
    precio_venta_producto: [0, [Validators.required, Validators.min(0)]],
    costo_producto: [0, [Validators.required, Validators.min(0)]],
    garantia_producto: [0, [Validators.required, Validators.min(0)]],
    descripcion_producto: [''],
    stock_disponible_producto: [0, [Validators.required, Validators.min(0)]],
    stock_minimo_producto: [0, [Validators.required, Validators.min(0)]],
    controla_stock: ['S' as 'S' | 'N', Validators.required],
    ultima_actualizacion_producto: [''],
  });

  constructor() {
    this.form.controls.ultima_actualizacion_producto.disable();
    this.cargarDatos();
    const id = this.route.snapshot.paramMap.get('id');
    if (this.route.snapshot.url[0]?.path === 'nuevo') this.nuevo();
    if (id) this.editandoId.set(Number(id));
  }

  protected cargarDatos(): void {
    this.cargando.set(true);
    forkJoin({ productos: this.service.obtenerProductos(), marcas: this.service.obtenerMarcas(), tipos: this.service.obtenerTiposProducto() }).subscribe({
      next: ({ productos, marcas, tipos }) => {
        this.productos.set(productos);
        this.marcas.set(marcas);
        this.tiposProducto.set(tipos);
        this.cargando.set(false);
        const id = this.editandoId();
        if (id !== null) {
          const producto = productos.find((item) => item.codigo_producto === id);
          if (producto) this.cargarEnFormulario(producto);
          this.formularioVisible.set(true);
        }
      },
      error: () => { this.error.set('No se pudieron cargar los productos y sus opciones.'); this.cargando.set(false); },
    });
  }

  protected actualizarBusqueda(event: Event): void { this.busqueda.set((event.target as HTMLInputElement).value); }

  protected nuevo(): void {
    this.editandoId.set(null);
    this.form.reset({ codigo_producto: 0, nombre_producto: '', codigo_marca: 0, codigo_tipo_producto: 0, modelo_producto: '', precio_venta_producto: 0, costo_producto: 0, garantia_producto: 0, descripcion_producto: '', stock_disponible_producto: 0, stock_minimo_producto: 0, controla_stock: 'S', ultima_actualizacion_producto: this.formatoFechaLocal(new Date()) });
    this.formularioVisible.set(true);
    void this.router.navigate(['/productos/nuevo']);
  }

  protected editar(producto: Producto): void {
    this.editandoId.set(producto.codigo_producto);
    this.cargarEnFormulario(producto);
    this.formularioVisible.set(true);
    void this.router.navigate(['/productos', producto.codigo_producto, 'editar']);
  }

  private cargarEnFormulario(producto: Producto): void {
    this.form.patchValue({
      ...producto,
      modelo_producto: producto.modelo_producto ?? '',
      descripcion_producto: producto.descripcion_producto ?? '',
      ultima_actualizacion_producto: producto.ultima_actualizacion_producto
        ? this.formatoFechaLocal(new Date(producto.ultima_actualizacion_producto))
        : '',
    });
  }

  protected guardar(): void {
    if (this.form.invalid) { this.form.markAllAsTouched(); this.error.set(formValidationMessage(this.form)); return; }
    this.guardando.set(true);
    const formulario = this.form.getRawValue();
    const datos = {
      nombre_producto: formulario.nombre_producto,
      codigo_marca: formulario.codigo_marca,
      codigo_tipo_producto: formulario.codigo_tipo_producto,
      modelo_producto: formulario.modelo_producto,
      precio_venta_producto: formulario.precio_venta_producto,
      costo_producto: formulario.costo_producto,
      garantia_producto: formulario.garantia_producto,
      descripcion_producto: formulario.descripcion_producto,
      stock_disponible_producto: formulario.stock_disponible_producto,
      stock_minimo_producto: formulario.stock_minimo_producto,
      controla_stock: formulario.controla_stock,
    };
    const request = this.editandoId() === null ? this.service.crearProducto(datos) : this.service.actualizarProducto(this.editandoId()!, datos);
    request.subscribe({ next: () => this.cancelar(), error: (respuesta) => { this.error.set(apiErrorMessage(respuesta.error, 'No se pudo guardar el producto.')); this.guardando.set(false); } });
  }

  private formatoFechaLocal(fecha: Date): string {
    const fechaLocal = new Date(fecha.getTime() - fecha.getTimezoneOffset() * 60_000);
    return fechaLocal.toISOString().slice(0, 16);
  }

  protected eliminar(producto: Producto): void {
    if (!confirm(`¿Eliminar el producto "${producto.nombre_producto}"?`)) return;
    this.service.eliminarProducto(producto.codigo_producto).subscribe({ next: () => this.cargarDatos(), error: () => this.error.set('No se pudo eliminar el producto.') });
  }

  protected cancelar(): void {
    this.formularioVisible.set(false);
    this.editandoId.set(null);
    this.guardando.set(false);
    void this.router.navigate(['/productos']);
    this.cargarDatos();
  }
}
