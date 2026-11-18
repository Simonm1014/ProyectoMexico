-- =====================================================================
-- PROYECTO: Proyecto_IngSoft - esquema consolidado (Sprint 1 + Sprint 2)
-- PostgreSQL 18
--
-- Estado final del modelo del Sprint 2 (Sprint2_Proyecto_IngSoft.sql) en un solo
-- script para una base NUEVA y vacía. Es repetible: usa IF NOT EXISTS y
-- ON CONFLICT, de modo que volver a ejecutarlo no duplica ni borra datos.
--
-- Extensiones que el Sprint 2 no trae y que necesita la aplicación:
--   * tickets.categoria          (HU-07: categoría de mantenimiento)
--   * ticket_asignaciones        (HU-07: historial de asignaciones)
--
-- La autorización de la aplicación se apoya en ticket_participantes;
-- id_solicitante e id_responsable se mantienen sincronizados con ella.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- Sprint 1: acceso, usuarios, roles y permisos
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS roles (
    id_rol SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    id_rol INTEGER NOT NULL,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_usuario_rol FOREIGN KEY (id_rol) REFERENCES roles(id_rol)
);

CREATE TABLE IF NOT EXISTS permisos (
    id_permiso SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

CREATE TABLE IF NOT EXISTS rol_permisos (
    id_rol INTEGER NOT NULL,
    id_permiso INTEGER NOT NULL,
    PRIMARY KEY (id_rol, id_permiso),
    FOREIGN KEY (id_rol) REFERENCES roles(id_rol),
    FOREIGN KEY (id_permiso) REFERENCES permisos(id_permiso)
);

-- ---------------------------------------------------------------------
-- Sprint 2: catálogos
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS areas (
    id_area SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categorias_equipo (
    id_categoria SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS equipos (
    id_equipo SERIAL PRIMARY KEY,
    codigo VARCHAR(50) NOT NULL UNIQUE,
    nombre VARCHAR(150) NOT NULL,
    descripcion TEXT,
    marca VARCHAR(100),
    modelo VARCHAR(100),
    numero_serie VARCHAR(100),
    ubicacion VARCHAR(150),
    id_area INTEGER NOT NULL,
    id_categoria INTEGER NOT NULL,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    requiere_preventivo BOOLEAN NOT NULL DEFAULT FALSE,
    periodicidad_valor INTEGER,
    periodicidad_unidad VARCHAR(20),
    fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_equipo_area FOREIGN KEY (id_area) REFERENCES areas(id_area),
    CONSTRAINT fk_equipo_categoria FOREIGN KEY (id_categoria)
        REFERENCES categorias_equipo(id_categoria),
    CONSTRAINT chk_periodicidad CHECK (
        (requiere_preventivo = FALSE
            AND periodicidad_valor IS NULL AND periodicidad_unidad IS NULL)
        OR
        (requiere_preventivo = TRUE
            AND periodicidad_valor > 0
            AND periodicidad_unidad IN ('Dias', 'Semanas', 'Meses'))
    )
);

CREATE TABLE IF NOT EXISTS tipos_solicitud (
    id_tipo SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS prioridades (
    id_prioridad SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion TEXT,
    nivel INTEGER NOT NULL UNIQUE,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------
-- Tickets
-- ---------------------------------------------------------------------

CREATE SEQUENCE IF NOT EXISTS secuencia_folio_ticket;

CREATE TABLE IF NOT EXISTS tickets (
    id_ticket SERIAL PRIMARY KEY,
    folio VARCHAR(20) NOT NULL
        DEFAULT ('TCK-' || LPAD(nextval('secuencia_folio_ticket')::TEXT, 6, '0')),
    titulo VARCHAR(150) NOT NULL,
    descripcion TEXT,
    estado VARCHAR(30) NOT NULL DEFAULT 'Abierto',
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por INTEGER NOT NULL,
    id_equipo INTEGER,
    id_solicitante INTEGER NOT NULL,
    id_detectado_por INTEGER,
    id_responsable INTEGER,
    id_tipo INTEGER,
    id_prioridad INTEGER,
    fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    categoria VARCHAR(30),
    CONSTRAINT uq_ticket_folio UNIQUE (folio),
    CONSTRAINT fk_ticket_usuario FOREIGN KEY (creado_por) REFERENCES usuarios(id_usuario),
    CONSTRAINT fk_ticket_equipo FOREIGN KEY (id_equipo) REFERENCES equipos(id_equipo),
    CONSTRAINT fk_ticket_solicitante FOREIGN KEY (id_solicitante) REFERENCES usuarios(id_usuario),
    CONSTRAINT fk_ticket_detector FOREIGN KEY (id_detectado_por) REFERENCES usuarios(id_usuario),
    CONSTRAINT fk_ticket_responsable FOREIGN KEY (id_responsable) REFERENCES usuarios(id_usuario),
    CONSTRAINT fk_ticket_tipo FOREIGN KEY (id_tipo) REFERENCES tipos_solicitud(id_tipo),
    CONSTRAINT fk_ticket_prioridad FOREIGN KEY (id_prioridad) REFERENCES prioridades(id_prioridad)
);

CREATE TABLE IF NOT EXISTS ticket_participantes (
    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    tipo_participacion VARCHAR(30) NOT NULL,
    PRIMARY KEY (id_ticket, id_usuario),
    CONSTRAINT fk_participante_ticket FOREIGN KEY (id_ticket) REFERENCES tickets(id_ticket),
    CONSTRAINT fk_participante_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario),
    CONSTRAINT chk_tipo_participacion
        CHECK (tipo_participacion IN ('Solicitante', 'Responsable'))
);

CREATE TABLE IF NOT EXISTS ticket_evidencias (
    id_evidencia SERIAL PRIMARY KEY,
    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    nombre_archivo VARCHAR(255) NOT NULL,
    ruta_archivo VARCHAR(500) NOT NULL,
    tipo_mime VARCHAR(100),
    tamano_bytes BIGINT NOT NULL,
    fecha_subida TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_evidencia_ticket FOREIGN KEY (id_ticket) REFERENCES tickets(id_ticket),
    CONSTRAINT fk_evidencia_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario),
    CONSTRAINT chk_tamano_archivo CHECK (tamano_bytes > 0 AND tamano_bytes <= 10485760)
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

-- ---------------------------------------------------------------------
-- Índices para las consultas (HU-06)
-- ---------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_ticket_equipo ON tickets(id_equipo);
CREATE INDEX IF NOT EXISTS idx_ticket_solicitante ON tickets(id_solicitante);
CREATE INDEX IF NOT EXISTS idx_ticket_responsable ON tickets(id_responsable);
CREATE INDEX IF NOT EXISTS idx_ticket_prioridad ON tickets(id_prioridad);
CREATE INDEX IF NOT EXISTS idx_ticket_estado ON tickets(estado);
CREATE INDEX IF NOT EXISTS idx_ticket_folio ON tickets(folio);
CREATE INDEX IF NOT EXISTS idx_equipo_area ON equipos(id_area);
CREATE INDEX IF NOT EXISTS ticket_asignaciones_ticket_idx
    ON ticket_asignaciones (id_ticket, fecha_creacion DESC);

-- ---------------------------------------------------------------------
-- Datos iniciales
-- ---------------------------------------------------------------------

INSERT INTO roles (nombre, descripcion) VALUES
    ('Administrador', 'Administra usuarios, roles y el sistema'),
    ('Solicitante', 'Registra y consulta sus propios tickets'),
    ('Responsable', 'Gestiona los tickets que tiene asignados')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO permisos (nombre, descripcion) VALUES
    ('gestionar_usuarios', 'Registrar, actualizar y desactivar usuarios'),
    ('gestionar_roles', 'Consultar y administrar permisos de roles'),
    ('crear_tickets', 'Crear nuevos tickets'),
    ('ver_tickets', 'Consultar tickets propios o asignados'),
    ('gestionar_tickets', 'Actualizar tickets asignados'),
    ('consultar_equipos', 'Consultar equipos activos del inventario'),
    ('gestionar_catalogos', 'Administrar catalogos y equipos (HU-04)')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
ON CONFLICT DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r JOIN permisos p ON p.nombre IN ('crear_tickets', 'ver_tickets', 'consultar_equipos')
WHERE r.nombre = 'Solicitante'
ON CONFLICT DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r JOIN permisos p ON p.nombre IN ('ver_tickets', 'gestionar_tickets', 'consultar_equipos')
WHERE r.nombre = 'Responsable'
ON CONFLICT DO NOTHING;

INSERT INTO prioridades (nombre, descripcion, nivel) VALUES
    ('Baja', 'Solicitud de baja urgencia', 1),
    ('Media', 'Solicitud de urgencia moderada', 2),
    ('Alta', 'Solicitud de alta urgencia', 3),
    ('Critica', 'Solicitud que requiere atencion inmediata', 4)
ON CONFLICT DO NOTHING;

INSERT INTO tipos_solicitud (nombre, descripcion) VALUES
    ('Correctivo', 'Reparacion de un equipo por falla'),
    ('Preventivo', 'Mantenimiento programado'),
    ('Inspeccion', 'Revision del estado de un equipo')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO areas (nombre, descripcion) VALUES
    ('Sistemas', 'Area de tecnologia'),
    ('Administracion', 'Area administrativa'),
    ('Produccion', 'Area de produccion'),
    ('Mantenimiento', 'Area de mantenimiento')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO categorias_equipo (nombre, descripcion) VALUES
    ('Computadores', 'Equipos de computo'),
    ('Impresoras', 'Equipos de impresion'),
    ('Maquinaria', 'Equipos industriales'),
    ('Redes', 'Equipos de conectividad')
ON CONFLICT (nombre) DO NOTHING;

COMMIT;
