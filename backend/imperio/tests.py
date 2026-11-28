from types import SimpleNamespace
from datetime import timedelta

from django.contrib.auth.hashers import check_password
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient, force_authenticate
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .models import (
	Cliente,
	DetalleVenta,
	Empleado,
	EstadoServicio,
	Marca,
	MetodoPago,
	Perfil,
	Permiso,
	Producto,
	RelojCliente,
	Rol,
	Ruta,
	Servicio,
	TipoProducto,
	TipoServicio,
	Venta,
)
from .serializers import EmpleadoSerializer, PermisoSerializer, VentaSerializer


class RelationalIntegrityTests(TestCase):
	def setUp(self):
		self.rol = Rol.objects.create(nombre_rol='Administrador')
		self.perfil = Perfil.objects.create(nombre_perfil='Administrador', codigo_rol=self.rol)
		self.empleado = Empleado.objects.create(
			identificacion_empleado=1022143958,
			nombre_empleado='Prueba',
			primer_apellido_empleado='Empleado',
			correo_empleado='empleado@example.com',
			password='hash',
			codigo_perfil_empleado=self.perfil,
		)
		self.cliente = Cliente.objects.create(
			identificacion_cliente=900000001,
			nombre_cliente='Cliente',
			primer_apellido_cliente='Prueba',
			identificacion_empleado=self.empleado,
		)

	def test_employee_with_client_records_cannot_be_deleted(self):
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(is_authenticated=True, perfil=1))
		response = client.delete(f'/api/empleados/{self.empleado.pk}/')

		self.assertEqual(response.status_code, 400)
		self.assertIn('registros relacionados', response.data['detail'])
		self.assertTrue(Empleado.objects.filter(pk=self.empleado.pk).exists())

	def test_cliente_create_uses_authenticated_employee(self):
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(
			id=self.empleado.pk,
			is_authenticated=True,
			perfil=1,
		))
		response = client.post('/api/clientes/', {
			'identificacion_cliente': 900000002,
			'nombre_cliente': 'Otro',
			'primer_apellido_cliente': 'Cliente',
			'identificacion_empleado': 999999999,
		}, format='json')

		self.assertEqual(response.status_code, 201, response.data)
		self.assertEqual(response.data['identificacion_empleado'], self.empleado.pk)
		self.assertEqual(
			Cliente.objects.get(pk=900000002).identificacion_empleado_id,
			self.empleado.pk,
		)

	def test_cliente_update_uses_authenticated_employee(self):
		otro_empleado = Empleado.objects.create(
			identificacion_empleado=1022143959,
			nombre_empleado='Otro',
			primer_apellido_empleado='Empleado',
			correo_empleado='otro@example.com',
			password='hash',
			codigo_perfil_empleado=self.perfil,
		)
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(
			id=otro_empleado.pk,
			is_authenticated=True,
			perfil=1,
		))
		response = client.patch(
			f'/api/clientes/{self.cliente.pk}/',
			{'nombre_cliente': 'Actualizado', 'identificacion_empleado': self.empleado.pk},
			format='json',
		)

		self.assertEqual(response.status_code, 200, response.data)
		self.assertEqual(response.data['identificacion_empleado'], otro_empleado.pk)
		self.cliente.refresh_from_db()
		self.assertEqual(self.cliente.identificacion_empleado_id, otro_empleado.pk)

	def test_delivered_service_cannot_be_updated(self):
		marca = Marca.objects.create(nombre_marca='Marca')
		reloj = RelojCliente.objects.create(
			codigo_cliente=self.cliente,
			codigo_marca=marca,
			modelo='Reloj',
		)
		tipo = TipoServicio.objects.create(nombre_tipo_servicio='Reparación')
		estado = EstadoServicio.objects.create(nombre_estado_reparacion='Entregado')
		servicio = Servicio.objects.create(
			codigo_tecnico=self.empleado,
			codigo_tipo_servicio=tipo,
			codigo_estado_servicio=estado,
			codigo_reloj_cliente=reloj,
			fecha_servicio=timezone.now(),
			descripcion_falla='Falla original',
		)
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(
			id=self.empleado.pk,
			is_authenticated=True,
			perfil=1,
		))

		response = client.patch(
			f'/api/servicios/{servicio.pk}/',
			{'descripcion_falla': 'Falla modificada'},
			format='json',
		)

		self.assertEqual(response.status_code, 400)
		self.assertIn('ya fue entregado', response.data['detail'])
		servicio.refresh_from_db()
		self.assertEqual(servicio.descripcion_falla, 'FALLA ORIGINAL')

	def test_product_timestamp_is_automatic_and_read_only(self):
		marca = Marca.objects.create(nombre_marca='Marca')
		tipo = TipoProducto.objects.create(nombre_tipo_producto='Reloj')
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(
			id=self.empleado.pk,
			is_authenticated=True,
			perfil=1,
		))
		injected_timestamp = '2000-01-01T00:00:00Z'
		antes_de_crear = timezone.now()

		response = client.post('/api/productos/', {
			'nombre_producto': 'Producto',
			'codigo_marca': marca.pk,
			'codigo_tipo_producto': tipo.pk,
			'precio_venta_producto': '20.00',
			'costo_producto': '10.00',
			'garantia_producto': 1,
			'stock_disponible_producto': 10,
			'stock_minimo_producto': 1,
			'controla_stock': 'S',
			'ultima_actualizacion_producto': injected_timestamp,
		}, format='json')

		self.assertEqual(response.status_code, 201, response.data)
		fecha_creacion = parse_datetime(response.data['ultima_actualizacion_producto'])
		self.assertIsNotNone(fecha_creacion)
		self.assertGreaterEqual(fecha_creacion, antes_de_crear)
		self.assertLessEqual(fecha_creacion, timezone.now())
		producto = Producto.objects.get(pk=response.data['codigo_producto'])
		fecha_antigua = timezone.now() - timedelta(days=1)
		Producto.objects.filter(pk=producto.pk).update(ultima_actualizacion_producto=fecha_antigua)

		response = client.patch(
			f'/api/productos/{producto.pk}/',
			{
				'nombre_producto': 'Actualizado',
				'ultima_actualizacion_producto': injected_timestamp,
			},
			format='json',
		)

		self.assertEqual(response.status_code, 200, response.data)
		producto.refresh_from_db()
		self.assertGreater(producto.ultima_actualizacion_producto, fecha_antigua)
		self.assertNotEqual(producto.ultima_actualizacion_producto.isoformat(), injected_timestamp)

	def test_catalog_records_can_be_updated(self):
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(is_authenticated=True, perfil=1))
		casos = (
			(Marca, 'marcas', 'nombre_marca', {'nombre_marca': 'Marca actualizada'}),
			(MetodoPago, 'metodos-pago', 'nombre_metodo_pago', {'nombre_metodo_pago': 'Transferencia'}),
			(TipoServicio, 'tipos-servicio', 'nombre_tipo_servicio', {'nombre_tipo_servicio': 'Cambio de pila'}),
			(EstadoServicio, 'estados-servicio', 'nombre_estado_reparacion', {'nombre_estado_reparacion': 'En proceso'}),
		)

		for modelo, ruta, campo_nombre, datos in casos:
			registro = modelo.objects.create(**{campo_nombre: 'Original'})
			response = client.put(f'/api/{ruta}/{registro.pk}/', datos, format='json')

			self.assertEqual(response.status_code, 200, response.data)
			registro.refresh_from_db()
			self.assertEqual(getattr(registro, campo_nombre), next(iter(datos.values())).upper())

	def test_catalog_records_with_references_cannot_be_deleted(self):
		marca = Marca.objects.create(nombre_marca='Marca')
		metodo_pago = MetodoPago.objects.create(nombre_metodo_pago='Efectivo')
		tipo_servicio = TipoServicio.objects.create(nombre_tipo_servicio='Reparacion')
		estado_servicio = EstadoServicio.objects.create(nombre_estado_reparacion='Recibido')
		reloj = RelojCliente.objects.create(
			codigo_cliente=self.cliente,
			codigo_marca=marca,
			modelo='Reloj',
		)
		Venta.objects.create(
			identificacion_cliente_venta=self.cliente,
			identificacion_empleado_venta=self.empleado,
			total_venta='0.00',
			fecha_venta=timezone.now(),
			codigo_metodo_pago=metodo_pago,
		)
		Servicio.objects.create(
			codigo_tecnico=self.empleado,
			codigo_tipo_servicio=tipo_servicio,
			codigo_estado_servicio=estado_servicio,
			codigo_reloj_cliente=reloj,
			fecha_servicio=timezone.now(),
			descripcion_falla='Falla de prueba',
		)
		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(is_authenticated=True, perfil=1))
		casos = (
			('marcas', marca),
			('metodos-pago', metodo_pago),
			('tipos-servicio', tipo_servicio),
			('estados-servicio', estado_servicio),
		)

		for ruta, registro in casos:
			response = client.delete(f'/api/{ruta}/{registro.pk}/')

			self.assertEqual(response.status_code, 400, response.data)
			self.assertIn('registros relacionados', response.data['detail'])
			self.assertTrue(type(registro).objects.filter(pk=registro.pk).exists())

	def test_blank_password_preserves_existing_and_nonblank_changes_it(self):
		password_anterior = self.empleado.password
		sin_cambio = EmpleadoSerializer(
			self.empleado,
			data={'password': ''},
			partial=True,
		)

		self.assertTrue(sin_cambio.is_valid(), sin_cambio.errors)
		sin_cambio.save()
		self.assertEqual(self.empleado.password, password_anterior)

		con_cambio = EmpleadoSerializer(
			self.empleado,
			data={'password': 'NuevaClave123!'},
			partial=True,
		)

		self.assertTrue(con_cambio.is_valid(), con_cambio.errors)
		con_cambio.save()
		self.assertNotEqual(self.empleado.password, password_anterior)
		self.assertTrue(check_password('NuevaClave123!', self.empleado.password))

	def test_refresh_token_rotates_with_ten_minute_lifetime(self):
		self.assertEqual(api_settings.REFRESH_TOKEN_LIFETIME, timedelta(minutes=10))
		self.assertTrue(api_settings.ROTATE_REFRESH_TOKENS)
		refresh = RefreshToken.for_user(self.empleado)
		refresh['perfil'] = self.perfil.pk
		jti_anterior = refresh['jti']

		response = APIClient().post(
			'/api/token/refresh/',
			{'refresh': str(refresh)},
			format='json',
		)

		self.assertEqual(response.status_code, 200)
		self.assertIn('refresh', response.data)
		nuevo_refresh = RefreshToken(response.data['refresh'])
		self.assertNotEqual(nuevo_refresh['jti'], jti_anterior)
		self.assertEqual(nuevo_refresh['user_id'], str(self.empleado.pk))
		self.assertEqual(nuevo_refresh['perfil'], self.perfil.pk)
		nuevo_access = AccessToken(response.data['access'])
		self.assertEqual(nuevo_access['user_id'], str(self.empleado.pk))
		self.assertEqual(nuevo_access['perfil'], self.perfil.pk)

	def test_sale_serializer_creates_details_with_foreign_key_ids(self):
		marca = Marca.objects.create(nombre_marca='Marca')
		tipo_producto = TipoProducto.objects.create(nombre_tipo_producto='Reloj')
		producto = Producto.objects.create(
			nombre_producto='Reloj',
			codigo_marca=marca,
			codigo_tipo_producto=tipo_producto,
			precio_venta_producto='25.00',
			costo_producto='10.00',
			garantia_producto=1,
			stock_disponible_producto=3,
			stock_minimo_producto=1,
			controla_stock='S',
		)
		metodo_pago = MetodoPago.objects.create(nombre_metodo_pago='Efectivo')
		serializer = VentaSerializer(data={
			'identificacion_cliente_venta': self.cliente.pk,
			'identificacion_empleado_venta': self.empleado.pk,
			'total_venta': '25.00',
			'fecha_venta': timezone.now(),
			'codigo_metodo_pago': metodo_pago.pk,
			'lineas': [{
				'codigo_producto': producto.pk,
				'cantidad_producto': 1,
				'precio_unitario_producto': '25.00',
			}],
		})

		self.assertTrue(serializer.is_valid(), serializer.errors)
		venta = serializer.save()
		detalle = DetalleVenta.objects.get(codigo_venta_id=venta.pk)

		self.assertEqual(detalle.codigo_producto_id, producto.pk)
		self.assertEqual(Producto.objects.get(pk=producto.pk).stock_disponible_producto, 2)
		self.assertIsNotNone(Producto.objects.get(pk=producto.pk).ultima_actualizacion_producto)
		self.assertEqual(VentaSerializer(venta).data['identificacion_empleado_venta'], self.empleado.pk)

	def test_permission_exposes_composite_key_as_api_id(self):
		ruta = Ruta.objects.create(
			nombre_ruta='Clientes',
			url_ruta='/clientes/',
			nodo_ruta='N',
			orden_ruta=1,
		)
		serializer = PermisoSerializer(data={
			'codigo_perfil_permiso': self.perfil.pk,
			'codigo_ruta_permiso': ruta.pk,
			'consultar': 'S',
			'insertar': 'N',
			'modificar': 'N',
			'eliminar': 'N',
		})
		self.assertTrue(serializer.is_valid(), serializer.errors)
		permiso = serializer.save()

		data = PermisoSerializer(permiso).data

		self.assertEqual(permiso.pk, (self.perfil.pk, ruta.pk))
		self.assertEqual(data['id'], f'{self.perfil.pk}-{ruta.pk}')
		self.assertEqual(data['codigo_perfil_permiso'], self.perfil.pk)
		self.assertEqual(data['codigo_ruta_permiso'], ruta.pk)

		client = APIClient()
		client.force_authenticate(user=SimpleNamespace(is_authenticated=True, perfil=1))
		response = client.get(f'/api/permisos/{data["id"]}/')
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['id'], data['id'])

		duplicate = PermisoSerializer(data={
			'codigo_perfil_permiso': self.perfil.pk,
			'codigo_ruta_permiso': ruta.pk,
			'consultar': 'S',
			'insertar': 'N',
			'modificar': 'N',
			'eliminar': 'N',
		})
		self.assertFalse(duplicate.is_valid())

		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				Permiso.objects.create(
					codigo_perfil_permiso=self.perfil,
					codigo_ruta_permiso=ruta,
					consultar='S',
					insertar='N',
					modificar='N',
					eliminar='N',
				)

	def test_permission_update_can_change_composite_key(self):
		ruta_original = Ruta.objects.create(
			nombre_ruta='Clientes',
			url_ruta='/clientes/',
			nodo_ruta='N',
			orden_ruta=1,
		)
		ruta_nueva = Ruta.objects.create(
			nombre_ruta='Productos',
			url_ruta='/productos/',
			nodo_ruta='N',
			orden_ruta=2,
		)
		permiso = Permiso.objects.create(
			codigo_perfil_permiso=self.perfil,
			codigo_ruta_permiso=ruta_original,
			consultar='S',
			insertar='N',
			modificar='N',
			eliminar='N',
		)
		serializer = PermisoSerializer(
			permiso,
			data={
				'codigo_perfil_permiso': self.perfil.pk,
				'codigo_ruta_permiso': ruta_nueva.pk,
				'consultar': 'S',
				'insertar': 'N',
				'modificar': 'N',
				'eliminar': 'N',
			},
		)

		self.assertTrue(serializer.is_valid(), serializer.errors)
		actualizado = serializer.save()

		self.assertFalse(Permiso.objects.filter(pk=(self.perfil.pk, ruta_original.pk)).exists())
		self.assertTrue(Permiso.objects.filter(pk=(self.perfil.pk, ruta_nueva.pk)).exists())
		self.assertEqual(actualizado.pk, (self.perfil.pk, ruta_nueva.pk))
