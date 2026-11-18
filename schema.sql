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

CREATE TABLE IF NOT EXISTS equipos (
    id_equipo SERIAL PRIMARY KEY,
    codigo VARCHAR(30) NOT NULL UNIQUE,
    nombre VARCHAR(120) NOT NULL,
    area VARCHAR(100) NOT NULL,
    ubicacion VARCHAR(150) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS tickets (
    id_ticket SERIAL PRIMARY KEY,
    folio VARCHAR(40) NOT NULL,
    titulo VARCHAR(150) NOT NULL,
    descripcion TEXT,
    detectado_por VARCHAR(100),
    prioridad VARCHAR(20),
    categoria VARCHAR(30),
    tipo_solicitud VARCHAR(30),
    estado VARCHAR(30) NOT NULL DEFAULT 'Abierto',
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    id_equipo INTEGER REFERENCES equipos(id_equipo)
);

ALTER TABLE tickets ADD COLUMN IF NOT EXISTS folio VARCHAR(40);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS detectado_por VARCHAR(100);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS prioridad VARCHAR(20);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS categoria VARCHAR(30);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS tipo_solicitud VARCHAR(30);
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS id_equipo INTEGER REFERENCES equipos(id_equipo);
UPDATE tickets
SET folio = 'MT-' || LPAD(id_ticket::text, GREATEST(4, LENGTH(id_ticket::text)), '0')
WHERE folio IS NULL;
ALTER TABLE tickets ALTER COLUMN folio SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS tickets_folio_unique ON tickets (folio);

CREATE TABLE IF NOT EXISTS ticket_participantes (
    id_ticket INTEGER NOT NULL REFERENCES tickets(id_ticket),
    id_usuario INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    tipo_participacion VARCHAR(30) NOT NULL
        CHECK (tipo_participacion IN ('Solicitante', 'Responsable')),
    PRIMARY KEY (id_ticket, id_usuario)
);

CREATE TABLE IF NOT EXISTS ticket_adjuntos (
    id_adjunto SERIAL PRIMARY KEY,
    id_ticket INTEGER NOT NULL REFERENCES tickets(id_ticket),
    nombre_original VARCHAR(255) NOT NULL,
    nombre_archivo VARCHAR(80) NOT NULL UNIQUE,
    tipo_mime VARCHAR(40) NOT NULL,
    tamano INTEGER NOT NULL CHECK (tamano > 0 AND tamano <= 10485760),
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ticket_asignaciones (
    id_asignacion SERIAL PRIMARY KEY,
    id_ticket INTEGER NOT NULL REFERENCES tickets(id_ticket),
    responsable_anterior_id INTEGER REFERENCES usuarios(id_usuario),
    responsable_nuevo_id INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    realizado_por_id INTEGER NOT NULL REFERENCES usuarios(id_usuario),
    motivo VARCHAR(500),
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ticket_asignaciones_ticket_idx
    ON ticket_asignaciones (id_ticket, fecha_creacion DESC);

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
