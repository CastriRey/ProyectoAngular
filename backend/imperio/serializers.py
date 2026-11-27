from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from django.contrib.auth.hashers import make_password
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from .models import Cliente, DetalleVenta, Empleado, EstadoServicio, Marca, MetodoPago, Permiso, Perfil, Producto, RelojCliente, Rol, Ruta, Servicio, TipoProducto, TipoServicio, Venta


class ClienteSerializer(serializers.ModelSerializer):
	class Meta:
		model = Cliente
		fields = '__all__'
		extra_kwargs = {
			'identificacion_empleado': {'read_only': True},
		}


class EmpleadoSerializer(serializers.ModelSerializer):
	# La contraseña nunca se devuelve en las respuestas JSON.
	password = serializers.CharField(write_only=True, required=False, allow_blank=True)
	perfil_nombre = serializers.SerializerMethodField()

	class Meta:
		model = Empleado
		fields = '__all__'

	def get_perfil_nombre(self, empleado):
		# Mostramos el nombre del perfil para evitar otra petición desde Angular.
		return empleado.codigo_perfil_empleado.nombre_perfil

	def create(self, validated_data):
		# El hash evita guardar contraseñas legibles en PostgreSQL.
		password = validated_data.get('password')
		if not password:
			raise serializers.ValidationError({'password': 'La contraseña es obligatoria al crear un empleado.'})
		validated_data['password'] = make_password(password)
		return super().create(validated_data)

	def update(self, instance, validated_data):
		# Si el usuario deja la contraseña vacía al editar, conservamos la actual.
		password = validated_data.pop('password', None)
		if password:
			instance.password = make_password(password)
		return super().update(instance, validated_data)


class EmpleadoTokenRefreshSerializer(TokenRefreshSerializer):
	def validate(self, attrs):
		refresh = self.token_class(attrs['refresh'])
		empleado_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
		if empleado_id is None or not Empleado.objects.filter(pk=empleado_id).exists():
			raise AuthenticationFailed('El empleado asociado al token ya no existe.')

		data = {'access': str(refresh.access_token)}
		if api_settings.ROTATE_REFRESH_TOKENS:
			if api_settings.BLACKLIST_AFTER_ROTATION:
				try:
					refresh.blacklist()
				except AttributeError:
					pass

			refresh.set_jti()
			refresh.set_exp()
			refresh.set_iat()
			refresh.outstand()
			data['refresh'] = str(refresh)

		return data


class RolSerializer(serializers.ModelSerializer):
	class Meta:
		model = Rol
		fields = '__all__'


class PerfilSerializer(serializers.ModelSerializer):
	class Meta:
		model = Perfil
		fields = '__all__'


class RutaSerializer(serializers.ModelSerializer):
	class Meta:
		model = Ruta
		fields = '__all__'


class PermisoSerializer(serializers.ModelSerializer):
	id = serializers.SerializerMethodField()

	class Meta:
		model = Permiso
		fields = (
			'id',
			'codigo_perfil_permiso',
			'codigo_ruta_permiso',
			'consultar',
			'insertar',
			'modificar',
			'eliminar',
		)
		read_only_fields = ('id',)

	def get_id(self, permiso):
		return f'{permiso.codigo_perfil_permiso_id}-{permiso.codigo_ruta_permiso_id}'

	def validate(self, attrs):
		perfil = attrs.get(
			'codigo_perfil_permiso',
			getattr(self.instance, 'codigo_perfil_permiso', None),
		)
		ruta = attrs.get(
			'codigo_ruta_permiso',
			getattr(self.instance, 'codigo_ruta_permiso', None),
		)
		if perfil is None or ruta is None:
			return attrs

		existing = Permiso.objects.filter(
			codigo_perfil_permiso=perfil,
			codigo_ruta_permiso=ruta,
		)
		if self.instance is not None:
			existing = existing.exclude(pk=self.instance.pk)
		if existing.exists():
			raise serializers.ValidationError(
				{'codigo_ruta_permiso': 'Ya existe un permiso para este perfil y esta ruta.'}
			)
		return attrs

	@transaction.atomic
	def update(self, instance, validated_data):
		perfil = validated_data.get('codigo_perfil_permiso', instance.codigo_perfil_permiso)
		ruta = validated_data.get('codigo_ruta_permiso', instance.codigo_ruta_permiso)
		if (perfil.pk, ruta.pk) == instance.pk:
			return super().update(instance, validated_data)

		values = {
			field: validated_data.get(field, getattr(instance, field))
			for field in (
				'codigo_perfil_permiso',
				'codigo_ruta_permiso',
				'consultar',
				'insertar',
				'modificar',
				'eliminar',
			)
		}
		instance.delete()
		return Permiso.objects.create(**values)


class MarcaSerializer(serializers.ModelSerializer):
	class Meta:
		model = Marca
		fields = '__all__'


class MetodoPagoSerializer(serializers.ModelSerializer):
	class Meta:
		model = MetodoPago
		fields = '__all__'


class TipoServicioSerializer(serializers.ModelSerializer):
	class Meta:
		model = TipoServicio
		fields = '__all__'


class EstadoServicioSerializer(serializers.ModelSerializer):
	class Meta:
		model = EstadoServicio
		fields = '__all__'


class TipoProductoSerializer(serializers.ModelSerializer):
	class Meta:
		model = TipoProducto
		fields = '__all__'


class ProductoSerializer(serializers.ModelSerializer):
	marca_nombre = serializers.SerializerMethodField()
	tipo_producto_nombre = serializers.SerializerMethodField()

	class Meta:
		model = Producto
		fields = '__all__'
		read_only_fields = ('marca_nombre', 'tipo_producto_nombre', 'ultima_actualizacion_producto')

	def get_marca_nombre(self, producto):
		return producto.codigo_marca.nombre_marca

	def get_tipo_producto_nombre(self, producto):
		return producto.codigo_tipo_producto.nombre_tipo_producto

	def create(self, validated_data):
		validated_data['ultima_actualizacion_producto'] = timezone.now()
		return super().create(validated_data)

	def update(self, instance, validated_data):
		validated_data['ultima_actualizacion_producto'] = timezone.now()
		return super().update(instance, validated_data)


class DetalleVentaSerializer(serializers.ModelSerializer):
	producto_nombre = serializers.SerializerMethodField()

	class Meta:
		model = DetalleVenta
		fields = '__all__'
		read_only_fields = ('producto_nombre',)

	def get_producto_nombre(self, detalle):
		return detalle.codigo_producto.nombre_producto


class VentaSerializer(serializers.ModelSerializer):
	detalles = serializers.SerializerMethodField()
	servicios_relacionados = serializers.SerializerMethodField()
	cliente_nombre = serializers.SerializerMethodField()
	empleado_nombre = serializers.SerializerMethodField()
	metodo_pago_nombre = serializers.SerializerMethodField()
	lineas = serializers.ListField(write_only=True, required=False)
	servicios = serializers.ListField(write_only=True, required=False)

	class Meta:
		model = Venta
		fields = ('codigo_venta', 'identificacion_cliente_venta', 'identificacion_empleado_venta', 'total_venta', 'fecha_venta', 'codigo_metodo_pago', 'detalles', 'servicios_relacionados', 'cliente_nombre', 'empleado_nombre', 'metodo_pago_nombre', 'lineas', 'servicios')
		read_only_fields = ('cliente_nombre', 'empleado_nombre', 'metodo_pago_nombre', 'detalles', 'servicios_relacionados')

	def get_detalles(self, venta):
		items = DetalleVenta.objects.filter(codigo_venta=venta.codigo_venta)
		return DetalleVentaSerializer(items, many=True).data

	def get_servicios_relacionados(self, venta):
		servicios = []
		for servicio in Servicio.objects.filter(codigo_detalle_venta=venta.codigo_venta).order_by('codigo_servicio'):
			tipo = servicio.codigo_tipo_servicio
			estado = servicio.codigo_estado_servicio
			reloj = servicio.codigo_reloj_cliente
			servicios.append({
				'codigo_servicio': servicio.codigo_servicio,
				'codigo_tipo_servicio': servicio.codigo_tipo_servicio_id,
				'codigo_estado_servicio': servicio.codigo_estado_servicio_id,
				'codigo_reloj_cliente': servicio.codigo_reloj_cliente_id,
				'fecha_servicio': servicio.fecha_servicio,
				'descripcion_falla': servicio.descripcion_falla,
				'tipo_servicio_nombre': tipo.nombre_tipo_servicio,
				'estado_servicio_nombre': estado.nombre_estado_reparacion,
				'reloj_cliente_nombre': reloj.modelo,
			})
		return servicios

	def get_cliente_nombre(self, venta):
		cliente = venta.identificacion_cliente_venta
		return f'{cliente.nombre_cliente} {cliente.primer_apellido_cliente}'

	def get_empleado_nombre(self, venta):
		empleado = venta.identificacion_empleado_venta
		return f'{empleado.nombre_empleado} {empleado.primer_apellido_empleado}'

	def get_metodo_pago_nombre(self, venta):
		return venta.codigo_metodo_pago.nombre_metodo_pago

	def create(self, validated_data):
		lineas = validated_data.pop('lineas', [])
		servicios = validated_data.pop('servicios', [])
		if not lineas and not servicios:
			raise serializers.ValidationError({'lineas': 'La venta debe incluir al menos un producto o servicio.'})
		with transaction.atomic():
			cantidades = {}
			for linea in lineas:
				try:
					producto_id = int(linea['codigo_producto'])
					cantidad = int(linea['cantidad_producto'])
				except (KeyError, TypeError, ValueError) as error:
					raise serializers.ValidationError({'lineas': 'Cada producto debe incluir un código y una cantidad válida.'}) from error
				if cantidad < 1:
					raise serializers.ValidationError({'lineas': 'La cantidad de cada producto debe ser mayor que cero.'})
				cantidades[producto_id] = cantidades.get(producto_id, 0) + cantidad

			productos = {
				producto.codigo_producto: producto
				for producto in Producto.objects.select_for_update().filter(codigo_producto__in=cantidades)
			}
			for producto_id, cantidad in cantidades.items():
				producto = productos.get(producto_id)
				if not producto:
					raise serializers.ValidationError({'lineas': f'El producto {producto_id} no existe.'})
				if producto.controla_stock == 'S' and cantidad > producto.stock_disponible_producto:
					raise serializers.ValidationError({
						'lineas': (
							f'El producto "{producto.nombre_producto}" solo tiene '
							f'{producto.stock_disponible_producto} unidades disponibles; '
							f'no se pueden vender {cantidad}.'
						),
					})

			venta = Venta.objects.create(**validated_data)
			for linea in lineas:
				datos_linea = dict(linea)
				producto_id = int(datos_linea.pop('codigo_producto'))
				DetalleVenta.objects.create(
					codigo_venta_id=venta.codigo_venta,
					codigo_producto_id=producto_id,
					**datos_linea,
				)
			for producto_id, cantidad in cantidades.items():
				producto = productos[producto_id]
				if producto.controla_stock == 'S':
					producto.stock_disponible_producto -= cantidad
					producto.ultima_actualizacion_producto = timezone.now()
					producto.save(update_fields=('stock_disponible_producto', 'ultima_actualizacion_producto'))
			estado_entregado = EstadoServicio.objects.filter(nombre_estado_reparacion__icontains='ENTREG').first()
			estados_finales = EstadoServicio.objects.filter(nombre_estado_reparacion__icontains='FINAL').values('codigo_estado_servicio')
			for servicio_id in servicios:
				servicio = Servicio.objects.filter(codigo_servicio=servicio_id, codigo_estado_servicio__in=estados_finales).first()
				if servicio:
					servicio.codigo_detalle_venta_id = venta.codigo_venta
					if estado_entregado:
						servicio.codigo_estado_servicio_id = estado_entregado.codigo_estado_servicio
					servicio.save(update_fields=('codigo_detalle_venta', 'codigo_estado_servicio'))
		return venta


class RelojClienteSerializer(serializers.ModelSerializer):
	cliente_nombre = serializers.SerializerMethodField()
	marca_nombre = serializers.SerializerMethodField()

	class Meta:
		model = RelojCliente
		fields = '__all__'
		read_only_fields = ('cliente_nombre', 'marca_nombre')

	def get_cliente_nombre(self, reloj):
		cliente = reloj.codigo_cliente
		return f'{cliente.nombre_cliente} {cliente.primer_apellido_cliente}'

	def get_marca_nombre(self, reloj):
		return reloj.codigo_marca.nombre_marca


class ServicioSerializer(serializers.ModelSerializer):
	cliente_id = serializers.SerializerMethodField()
	factura_venta_id = serializers.SerializerMethodField()
	tecnico_nombre = serializers.SerializerMethodField()
	tipo_servicio_nombre = serializers.SerializerMethodField()
	estado_servicio_nombre = serializers.SerializerMethodField()
	reloj_cliente_nombre = serializers.SerializerMethodField()
	cliente_nombre = serializers.SerializerMethodField()

	class Meta:
		model = Servicio
		fields = '__all__'
		read_only_fields = ('cliente_id', 'factura_venta_id', 'tecnico_nombre', 'tipo_servicio_nombre', 'estado_servicio_nombre', 'reloj_cliente_nombre', 'cliente_nombre')

	def get_cliente_id(self, servicio):
		return servicio.codigo_reloj_cliente.codigo_cliente_id

	def get_factura_venta_id(self, servicio):
		detalle = servicio.codigo_detalle_venta
		return detalle.codigo_venta_id if detalle else None

	def get_tecnico_nombre(self, servicio):
		empleado = servicio.codigo_tecnico
		return f'{empleado.nombre_empleado} {empleado.primer_apellido_empleado}'

	def get_tipo_servicio_nombre(self, servicio):
		return servicio.codigo_tipo_servicio.nombre_tipo_servicio

	def get_estado_servicio_nombre(self, servicio):
		return servicio.codigo_estado_servicio.nombre_estado_reparacion

	def get_reloj_cliente_nombre(self, servicio):
		reloj = servicio.codigo_reloj_cliente
		return f'{reloj.codigo_reloj_cliente} - {reloj.codigo_marca.nombre_marca} {reloj.modelo}'

	def get_cliente_nombre(self, servicio):
		cliente = servicio.codigo_reloj_cliente.codigo_cliente
		return f'{cliente.nombre_cliente} {cliente.primer_apellido_cliente}'
