import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, EventEmitter, Input, Output, signal, ViewEncapsulation } from '@angular/core';
import { FormGroup, ReactiveFormsModule } from '@angular/forms';

import { Cliente } from '../clientes/cliente';
import { Empleado } from '../empleados/empleado';
import { Producto } from '../productos/producto';
import { MetodoPagoOption } from './ventas.service';
import { ServicioRelacionado, VentaLinea } from './venta';

@Component({
  selector: 'app-venta-form',
  imports: [ReactiveFormsModule, DecimalPipe, DatePipe],
  templateUrl: './venta-form.component.html',
  styleUrl: './venta-form.component.css',
  encapsulation: ViewEncapsulation.None,
})
export class VentaFormComponent {
  @Input({ required: true }) form!: FormGroup;
  @Input({ required: true }) clientes: Cliente[] = [];
  @Input({ required: true }) productos: Producto[] = [];
  @Input({ required: true }) metodosPago: MetodoPagoOption[] = [];
  @Input({ required: true }) serviciosFinalizados: ServicioRelacionado[] = [];
  @Input({ required: true }) serviciosSeleccionados: number[] = [];
  @Input({ required: true }) lineas: VentaLinea[] = [];
  @Input({ required: true }) total = 0;
  @Input({ required: true }) guardando = false;
  @Input({ required: true }) error = '';
  @Input() confirmacionVisible = false;
  @Output() readonly clienteChange = new EventEmitter<void>();
  @Output() readonly servicioChange = new EventEmitter<{ id: number; event: Event }>();
  @Output() readonly cantidadLineaChange = new EventEmitter<{ id: number; event: Event }>();
  @Output() readonly agregarProducto = new EventEmitter<Producto>();
  @Output() readonly quitarProducto = new EventEmitter<VentaLinea>();
  @Output() readonly solicitarConfirmacion = new EventEmitter<void>();
  @Output() readonly completarVenta = new EventEmitter<void>();
  @Output() readonly cancelarConfirmacion = new EventEmitter<void>();
  @Output() readonly cancelar = new EventEmitter<void>();

  protected readonly busquedaCliente = signal('');
  protected readonly busquedaProducto = signal('');
  protected readonly mostrarClientes = signal(false);
  protected readonly mostrarProductos = signal(false);

  protected clientesCoincidentes(): Cliente[] {
    const texto = this.busquedaCliente().trim().toLowerCase();
    const clientes = texto
      ? this.clientes.filter((cliente) => `${cliente.identificacion_cliente} ${cliente.nombre_cliente} ${cliente.primer_apellido_cliente} ${cliente.segundo_apellido_cliente ?? ''} ${cliente.correo_cliente ?? ''}`.toLowerCase().includes(texto))
      : this.clientes;
    return clientes.slice(0, 10);
  }

  protected productosCoincidentes(): Producto[] {
    const texto = this.busquedaProducto().trim().toLowerCase();
    const productos = texto
      ? this.productos.filter((producto) => `${producto.codigo_producto} ${producto.nombre_producto} ${producto.modelo_producto ?? ''} ${producto.marca_nombre ?? ''}`.toLowerCase().includes(texto))
      : this.productos;
    return productos.slice(0, 10);
  }

  protected actualizarBusquedaCliente(event: Event): void {
    this.busquedaCliente.set((event.target as HTMLInputElement).value);
    this.mostrarClientes.set(true);
    this.form.controls['identificacion_cliente_venta'].setValue(0);
    this.clienteChange.emit();
  }

  protected seleccionarCliente(cliente: Cliente): void {
    this.form.controls['identificacion_cliente_venta'].setValue(cliente.identificacion_cliente);
    this.busquedaCliente.set(`${cliente.identificacion_cliente} - ${cliente.nombre_cliente} ${cliente.primer_apellido_cliente}`);
    this.mostrarClientes.set(false);
    this.clienteChange.emit();
  }

  protected clienteSeleccionado(): Cliente | null {
    const id = this.form.controls['identificacion_cliente_venta'].value;
    return this.clientes.find((cliente) => cliente.identificacion_cliente === id) ?? null;
  }

  protected abrirBusquedaClientes(): void { this.mostrarClientes.set(true); }

  protected actualizarBusquedaProducto(event: Event): void {
    this.busquedaProducto.set((event.target as HTMLInputElement).value);
    this.mostrarProductos.set(true);
  }

  protected seleccionarProducto(producto: Producto): void {
    this.busquedaProducto.set('');
    this.mostrarProductos.set(false);
    this.agregarProducto.emit(producto);
  }

  protected abrirBusquedaProductos(): void { this.mostrarProductos.set(true); }

  protected cerrarDropdownCliente(event: FocusEvent): void {
    const wrapper = event.currentTarget as HTMLElement;
    const target = event.relatedTarget as Node | null;
    if (!target || !wrapper.contains(target)) this.mostrarClientes.set(false);
  }

  protected cerrarDropdownProducto(event: FocusEvent): void {
    const wrapper = event.currentTarget as HTMLElement;
    const target = event.relatedTarget as Node | null;
    if (!target || !wrapper.contains(target)) this.mostrarProductos.set(false);
  }

  protected solicitarConfirmacionVenta(): void { this.solicitarConfirmacion.emit(); }
  protected servicioSeleccionadoParaConfirmar(): ServicioRelacionado[] {
    return this.serviciosFinalizados.filter((servicio) => this.serviciosSeleccionados.includes(servicio.codigo_servicio));
  }
  protected metodoPagoSeleccionado(): string {
    const id = this.form.controls['codigo_metodo_pago'].value;
    return this.metodosPago.find((metodo) => metodo.codigo_metodo_pago === id)?.nombre_metodo_pago ?? '';
  }
  protected productoDeLinea(linea: VentaLinea): Producto | undefined {
    return this.productos.find((producto) => producto.codigo_producto === linea.codigo_producto);
  }
  protected maximoStock(linea: VentaLinea): number | null {
    const producto = this.productoDeLinea(linea);
    return producto?.controla_stock === 'S' ? producto.stock_disponible_producto : null;
  }
}
