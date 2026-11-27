from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404
from django.contrib.auth.hashers import check_password
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .models import Cliente, Empleado, EstadoServicio, Marca, MetodoPago, Permiso, Perfil, Producto, RelojCliente, Rol, Ruta, Servicio, TipoProducto, TipoServicio, Venta
from .serializers import (
	ClienteSerializer,
	EmpleadoSerializer,
	EmpleadoTokenRefreshSerializer,
	PermisoSerializer,
	PerfilSerializer,
	RolSerializer,
	RutaSerializer,
	EstadoServicioSerializer,
	MarcaSerializer,
	MetodoPagoSerializer,
	ProductoSerializer,
	TipoProductoSerializer,
	TipoServicioSerializer,
	VentaSerializer,
	RelojClienteSerializer,
	ServicioSerializer,
)


class EmpleadoTokenRefreshView(TokenRefreshView):
	serializer_class = EmpleadoTokenRefreshSerializer


@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
def login_empleado(request):
	# El frontend envía estas dos propiedades desde el formulario de login.
	correo = request.data.get('correo')
	contrasena = request.data.get('contrasena')

	if not correo or not contrasena:
		return Response(
			{'error': 'Correo y contraseña son obligatorios'},
			status=status.HTTP_400_BAD_REQUEST,
		)

	try:
		empleado = Empleado.objects.get(correo_empleado__iexact=correo)
	except Empleado.DoesNotExist:
		return Response(
			{'error': 'Credenciales inválidas'},
			status=status.HTTP_401_UNAUTHORIZED,
		)

	# check_password compara la contraseña recibida contra el hash almacenado.
	if not check_password(contrasena, empleado.password):
		return Response(
			{'error': 'Credenciales inválidas'},
			status=status.HTTP_401_UNAUTHORIZED,
		)

	# RefreshToken genera un token corto de acceso y otro de renovación.
	refresh = RefreshToken.for_user(empleado)
	refresh['perfil'] = empleado.codigo_perfil_empleado_id
	return Response({
		'mensaje': 'Login exitoso',
		'empleado': {
			'id': empleado.identificacion_empleado,
			'nombre': empleado.nombre_empleado,
			'primer_apellido': empleado.primer_apellido_empleado,
			'correo': empleado.correo_empleado,
			'perfil': empleado.codigo_perfil_empleado_id,
		},
		'access': str(refresh.access_token),
		'refresh': str(refresh),
	})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mis_permisos(request):
	perfil = request.user.perfil
	if perfil == 1:
		return Response({'perfil': perfil, 'acceso_total': True, 'permisos': {}})

	permisos = {}
	for permiso in Permiso.objects.filter(codigo_perfil_permiso=perfil):
		ruta = Ruta.objects.filter(codigo_ruta=permiso.codigo_ruta_permiso_id).first()
		if ruta:
			permisos[ruta.url_ruta] = {
				'consultar': permiso.consultar.strip().upper(),
				'insertar': permiso.insertar.strip().upper(),
				'modificar': permiso.modificar.strip().upper(),
				'eliminar': permiso.eliminar.strip().upper(),
			}
	return Response({'perfil': perfil, 'acceso_total': False, 'permisos': permisos})


class ProtectedDeleteModelViewSet(viewsets.ModelViewSet):
	def perform_destroy(self, instance):
		try:
			instance.delete()
		except ProtectedError as error:
			raise ValidationError(
				{'detail': 'No se puede eliminar este registro porque tiene registros relacionados.'}
			) from error


class ClienteViewSet(ProtectedDeleteModelViewSet):
	queryset = Cliente.objects.all().order_by('identificacion_cliente')
	serializer_class = ClienteSerializer

	def perform_create(self, serializer):
		empleado = get_object_or_404(Empleado, pk=self.request.user.id)
		serializer.save(identificacion_empleado=empleado)

	def perform_update(self, serializer):
		empleado = get_object_or_404(Empleado, pk=self.request.user.id)
		serializer.save(identificacion_empleado=empleado)


class EmpleadoViewSet(ProtectedDeleteModelViewSet):
	queryset = Empleado.objects.all().order_by('identificacion_empleado')
	serializer_class = EmpleadoSerializer


class RolViewSet(ProtectedDeleteModelViewSet):
	queryset = Rol.objects.all().order_by('codigo_rol')
	serializer_class = RolSerializer


class PerfilViewSet(ProtectedDeleteModelViewSet):
	queryset = Perfil.objects.all().order_by('codigo_perfil')
	serializer_class = PerfilSerializer


class RutaViewSet(ProtectedDeleteModelViewSet):
	queryset = Ruta.objects.all().order_by('codigo_ruta')
	serializer_class = RutaSerializer


class PermisoViewSet(ProtectedDeleteModelViewSet):
	queryset = Permiso.objects.all().order_by('codigo_perfil_permiso_id', 'codigo_ruta_permiso_id')
	serializer_class = PermisoSerializer
	lookup_value_regex = r'\d+-\d+'

	def get_object(self):
		lookup_url_kwarg = self.lookup_url_kwarg or self.lookup_field
		lookup_value = self.kwargs.get(lookup_url_kwarg)
		try:
			perfil_id, ruta_id = (int(value) for value in lookup_value.split('-', 1))
		except (AttributeError, ValueError) as error:
			raise NotFound('El identificador del permiso no es válido.') from error
		permiso = get_object_or_404(
			self.get_queryset(),
			codigo_perfil_permiso_id=perfil_id,
			codigo_ruta_permiso_id=ruta_id,
		)
		self.check_object_permissions(self.request, permiso)
		return permiso


class MarcaViewSet(ProtectedDeleteModelViewSet):
	queryset = Marca.objects.all().order_by('codigo_marca')
	serializer_class = MarcaSerializer


class MetodoPagoViewSet(ProtectedDeleteModelViewSet):
	queryset = MetodoPago.objects.all().order_by('codigo_metodo_pago')
	serializer_class = MetodoPagoSerializer


class TipoServicioViewSet(ProtectedDeleteModelViewSet):
	queryset = TipoServicio.objects.all().order_by('codigo_tipo_servicio')
	serializer_class = TipoServicioSerializer


class EstadoServicioViewSet(ProtectedDeleteModelViewSet):
	queryset = EstadoServicio.objects.all().order_by('codigo_estado_servicio')
	serializer_class = EstadoServicioSerializer


class TipoProductoViewSet(ProtectedDeleteModelViewSet):
	queryset = TipoProducto.objects.all().order_by('codigo_tipo_producto')
	serializer_class = TipoProductoSerializer


class ProductoViewSet(ProtectedDeleteModelViewSet):
	queryset = Producto.objects.all().order_by('codigo_producto')
	serializer_class = ProductoSerializer


class VentaViewSet(ProtectedDeleteModelViewSet):
	queryset = Venta.objects.all().order_by('-fecha_venta', '-codigo_venta')
	serializer_class = VentaSerializer


class RelojClienteViewSet(ProtectedDeleteModelViewSet):
	queryset = RelojCliente.objects.all().order_by('codigo_reloj_cliente')
	serializer_class = RelojClienteSerializer


class ServicioViewSet(ProtectedDeleteModelViewSet):
	queryset = Servicio.objects.all().order_by('-fecha_servicio', '-codigo_servicio')
	serializer_class = ServicioSerializer

	def perform_update(self, serializer):
		servicio = serializer.instance
		if 'entreg' in servicio.codigo_estado_servicio.nombre_estado_reparacion.casefold():
			raise ValidationError(
				{'detail': 'No se puede modificar un servicio que ya fue entregado.'}
			)
		serializer.save()
