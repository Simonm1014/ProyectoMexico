-- Esquema mínimo requerido por autenticación (HU-01) y autorización (HU-02).
-- Seguro para ejecutar en una base ya inicializada: conserva tablas y filas existentes.

CREATE TABLE IF NOT EXISTS roles (
    id_rol SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS permisos (
    id_permiso SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS rol_permisos (
    id_rol INTEGER NOT NULL REFERENCES roles(id_rol),
    id_permiso INTEGER NOT NULL REFERENCES permisos(id_permiso),
    PRIMARY KEY (id_rol, id_permiso)
);

CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    id_rol INTEGER NOT NULL REFERENCES roles(id_rol),
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tickets (
    id_ticket SERIAL PRIMARY KEY,
    titulo VARCHAR(150) NOT NULL,
    descripcion TEXT,
    estado VARCHAR(30) NOT NULL DEFAULT 'Abierto',
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por INTEGER NOT NULL REFERENCES usuarios(id_usuario)
);

CREATE TABLE IF NOT EXISTS ticket_participantes (
    id_ticket INTEGER NOT NULL REFERENCES tickets(id_ticket),
    id_usuario INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    tipo_participacion VARCHAR(30) NOT NULL
        CHECK (tipo_participacion IN ('Solicitante', 'Responsable')),
    PRIMARY KEY (id_ticket, id_usuario)
);

INSERT INTO roles (nombre, descripcion) VALUES
    ('Administrador', 'Administra tickets y el sistema'),
    ('Solicitante', 'Crea y consulta sus tickets'),
    ('Responsable', 'Consulta y gestiona tickets asignados')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO permisos (nombre, descripcion) VALUES
    ('gestionar_usuarios', 'Registrar, actualizar y desactivar usuarios'),
    ('gestionar_roles', 'Consultar y administrar permisos de roles'),
    ('crear_tickets', 'Crear tickets'),
    ('ver_tickets', 'Consultar tickets propios o asignados'),
    ('gestionar_tickets', 'Actualizar tickets asignados')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
ON CONFLICT DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r JOIN permisos p ON p.nombre IN ('crear_tickets', 'ver_tickets')
WHERE r.nombre = 'Solicitante'
ON CONFLICT DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r JOIN permisos p ON p.nombre IN ('ver_tickets', 'gestionar_tickets')
WHERE r.nombre = 'Responsable'
ON CONFLICT DO NOTHING;
