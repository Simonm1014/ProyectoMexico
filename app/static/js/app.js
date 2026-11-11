// Mostrar / ocultar contraseña en el inicio de sesión
document.querySelectorAll('.password-toggle').forEach(function (boton) {
  boton.addEventListener('click', function () {
    var campo = document.getElementById('password');
    var visible = campo.type === 'password';
    campo.type = visible ? 'text' : 'password';
    boton.setAttribute('aria-label', visible ? 'Ocultar contraseña' : 'Mostrar contraseña');
  });
});
