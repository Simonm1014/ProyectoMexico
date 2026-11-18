-- =====================================================================
-- PROYECTO: Proyecto_IngSoft - esquema completo (Sprint 1 + 2 + 3)
-- PostgreSQL 16+ (probado también con el motor del Sprint: 18)
--
-- Contenido: Proyecto_IngSoft_Sprint1-2-3.sql del equipo, SIN CAMBIOS, seguido de
-- las "EXTENSIONES DEL PROYECTO" del final (lo que la aplicación usa y ese SQL no trae).
--
-- Ejecútalo UNA sola vez sobre una base VACIA (el Sprint 1 usa CREATE TABLE sin
-- IF NOT EXISTS). Después: python seed.py
-- =====================================================================


-- ==========================================
-- PROYECTO: Proyecto_IngSoft
-- SPRINT 1: ACCESO Y USUARIOS
-- ==========================================

-- 1. Tabla de roles
CREATE TABLE roles (
    id_rol SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

-- 2. Tabla de usuarios
CREATE TABLE usuarios (
    id_usuario SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    id_rol INTEGER NOT NULL,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_usuario_rol
        FOREIGN KEY (id_rol)
        REFERENCES roles(id_rol)
);

-- 3. Tabla de permisos
CREATE TABLE permisos (
    id_permiso SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion VARCHAR(200)
);

-- 4. Relación entre roles y permisos
CREATE TABLE rol_permisos (
    id_rol INTEGER NOT NULL,
    id_permiso INTEGER NOT NULL,

    PRIMARY KEY (id_rol, id_permiso),

    FOREIGN KEY (id_rol)
        REFERENCES roles(id_rol),

    FOREIGN KEY (id_permiso)
        REFERENCES permisos(id_permiso)
);


-- ==========================================
-- SPRINT 1: GESTION DE TICKETS
-- ==========================================

-- 5. Tabla de tickets
CREATE TABLE tickets (
    id_ticket SERIAL PRIMARY KEY,
    titulo VARCHAR(150) NOT NULL,
    descripcion TEXT,
    estado VARCHAR(30) NOT NULL DEFAULT 'Abierto',
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    creado_por INTEGER NOT NULL,

    CONSTRAINT fk_ticket_usuario
        FOREIGN KEY (creado_por)
        REFERENCES usuarios(id_usuario)
);

-- 6. Tabla de participantes de tickets
CREATE TABLE ticket_participantes (
    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,
    tipo_participacion VARCHAR(30) NOT NULL,

    PRIMARY KEY (id_ticket, id_usuario),

    CONSTRAINT fk_participante_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_participante_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_tipo_participacion
        CHECK (tipo_participacion IN ('Solicitante', 'Responsable'))
);


-- ==========================================
-- INSERTAR ROLES DEL SISTEMA
-- ==========================================

INSERT INTO roles (nombre, descripcion)
VALUES
('Administrador', 'Administra usuarios, roles y el sistema'),
('Solicitante', 'Registra y consulta sus propios tickets'),
('Responsable', 'Gestiona los tickets que tiene asignados')
ON CONFLICT (nombre) DO NOTHING;

-- ==========================================
-- INSERTAR PERMISOS
-- ==========================================

INSERT INTO permisos (nombre, descripcion)
VALUES
('gestionar_usuarios', 'Registrar, actualizar y desactivar usuarios'),
('gestionar_roles', 'Administrar roles y permisos'),
('crear_tickets', 'Crear nuevos tickets'),
('ver_tickets', 'Consultar tickets propios o asignados'),
('gestionar_tickets', 'Actualizar tickets asignados')
ON CONFLICT (nombre) DO NOTHING;


-- ==========================================
-- ASIGNAR PERMISOS A LOS ROLES
-- ==========================================

-- ADMINISTRADOR: todos los permisos
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
ON CONFLICT DO NOTHING;

-- SOLICITANTE: crear y consultar tickets
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
JOIN permisos p ON p.nombre IN (
    'crear_tickets',
    'ver_tickets'
)
WHERE r.nombre = 'Solicitante'
ON CONFLICT DO NOTHING;

-- RESPONSABLE: consultar y gestionar tickets
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
JOIN permisos p ON p.nombre IN (
    'ver_tickets',
    'gestionar_tickets'
)
WHERE r.nombre = 'Responsable'
ON CONFLICT DO NOTHING;


SELECT
    r.nombre AS rol,
    p.nombre AS permiso
FROM rol_permisos rp
JOIN roles r ON rp.id_rol = r.id_rol
JOIN permisos p ON rp.id_permiso = p.id_permiso
ORDER BY r.id_rol, p.id_permiso;



-- =====================================================
-- PROYECTO: Proyecto_IngSoft
-- SPRINT 2: CATALOGOS Y TICKETS
-- POSTGRESQL 18
-- =====================================================

BEGIN;

-- =====================================================
-- 1. CATALOGO DE AREAS
-- =====================================================

CREATE TABLE IF NOT EXISTS areas (
    id_area SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================================================
-- 2. CATALOGO DE CATEGORIAS DE EQUIPOS
-- =====================================================

CREATE TABLE IF NOT EXISTS categorias_equipo (
    id_categoria SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

-- =====================================================
-- 3. CATALOGO DE EQUIPOS
-- =====================================================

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

    CONSTRAINT fk_equipo_area
        FOREIGN KEY (id_area)
        REFERENCES areas(id_area),

    CONSTRAINT fk_equipo_categoria
        FOREIGN KEY (id_categoria)
        REFERENCES categorias_equipo(id_categoria),

    CONSTRAINT chk_periodicidad
        CHECK (
            (requiere_preventivo = FALSE
             AND periodicidad_valor IS NULL
             AND periodicidad_unidad IS NULL)
            OR
            (requiere_preventivo = TRUE
             AND periodicidad_valor > 0
             AND periodicidad_unidad IN ('Dias', 'Semanas', 'Meses'))
        )
);

-- =====================================================
-- 4. CATALOGO DE TIPOS DE SOLICITUD
-- =====================================================

CREATE TABLE IF NOT EXISTS tipos_solicitud (
    id_tipo SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

-- =====================================================
-- 5. CATALOGO DE PRIORIDADES
-- =====================================================

CREATE TABLE IF NOT EXISTS prioridades (
    id_prioridad SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion TEXT,
    nivel INTEGER NOT NULL UNIQUE,
    estado BOOLEAN NOT NULL DEFAULT TRUE
);

-- Prioridades iniciales

INSERT INTO prioridades (nombre, descripcion, nivel)
VALUES
('Baja', 'Solicitud de baja urgencia', 1),
('Media', 'Solicitud de urgencia moderada', 2),
('Alta', 'Solicitud de alta urgencia', 3),
('Critica', 'Solicitud que requiere atencion inmediata', 4)
ON CONFLICT DO NOTHING;

-- Tipos de solicitud iniciales

INSERT INTO tipos_solicitud (nombre, descripcion)
VALUES
('Correctivo', 'Reparacion de un equipo por falla'),
('Preventivo', 'Mantenimiento programado'),
('Inspeccion', 'Revision del estado de un equipo')
ON CONFLICT (nombre) DO NOTHING;

-- =====================================================
-- 6. ACTUALIZAR TABLA TICKETS DEL SPRINT 1
-- =====================================================

-- Folio unico

CREATE SEQUENCE IF NOT EXISTS secuencia_folio_ticket;

ALTER TABLE tickets
ADD COLUMN IF NOT EXISTS folio VARCHAR(20);

-- Asignar folios a tickets anteriores

UPDATE tickets
SET folio = 'TCK-' ||
    LPAD(nextval('secuencia_folio_ticket')::TEXT, 6, '0')
WHERE folio IS NULL;

-- Generar folios automaticamente

ALTER TABLE tickets
ALTER COLUMN folio SET DEFAULT
('TCK-' || LPAD(nextval('secuencia_folio_ticket')::TEXT, 6, '0'));

ALTER TABLE tickets
ALTER COLUMN folio SET NOT NULL;

-- Nuevos campos del ticket

ALTER TABLE tickets
ADD COLUMN IF NOT EXISTS id_equipo INTEGER,
ADD COLUMN IF NOT EXISTS id_solicitante INTEGER,
ADD COLUMN IF NOT EXISTS id_detectado_por INTEGER,
ADD COLUMN IF NOT EXISTS id_responsable INTEGER,
ADD COLUMN IF NOT EXISTS id_tipo INTEGER,
ADD COLUMN IF NOT EXISTS id_prioridad INTEGER,
ADD COLUMN IF NOT EXISTS fecha_actualizacion TIMESTAMP
DEFAULT CURRENT_TIMESTAMP;

-- Los tickets anteriores conservan su creador como solicitante

UPDATE tickets
SET id_solicitante = creado_por
WHERE id_solicitante IS NULL;

ALTER TABLE tickets
ALTER COLUMN id_solicitante SET NOT NULL;

-- Relaciones con las tablas correspondientes

DO $$
BEGIN

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_ticket_folio'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT uq_ticket_folio UNIQUE (folio);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_equipo'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_equipo
        FOREIGN KEY (id_equipo)
        REFERENCES equipos(id_equipo);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_solicitante'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_solicitante
        FOREIGN KEY (id_solicitante)
        REFERENCES usuarios(id_usuario);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_detector'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_detector
        FOREIGN KEY (id_detectado_por)
        REFERENCES usuarios(id_usuario);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_responsable'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_responsable
        FOREIGN KEY (id_responsable)
        REFERENCES usuarios(id_usuario);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_tipo'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_tipo
        FOREIGN KEY (id_tipo)
        REFERENCES tipos_solicitud(id_tipo);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_prioridad'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_prioridad
        FOREIGN KEY (id_prioridad)
        REFERENCES prioridades(id_prioridad);
    END IF;

END $$;

-- =====================================================
-- 7. TABLA DE EVIDENCIAS Y ARCHIVOS ADJUNTOS
-- =====================================================

CREATE TABLE IF NOT EXISTS ticket_evidencias (
    id_evidencia SERIAL PRIMARY KEY,
    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,

    nombre_archivo VARCHAR(255) NOT NULL,
    ruta_archivo VARCHAR(500) NOT NULL,
    tipo_mime VARCHAR(100),
    tamano_bytes BIGINT NOT NULL,

    fecha_subida TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_evidencia_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_evidencia_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_tamano_archivo
        CHECK (tamano_bytes > 0 AND tamano_bytes <= 10485760)
);

-- =====================================================
-- 8. INDICES PARA FACILITAR LAS CONSULTAS
-- =====================================================

CREATE INDEX IF NOT EXISTS idx_ticket_equipo
ON tickets(id_equipo);

CREATE INDEX IF NOT EXISTS idx_ticket_solicitante
ON tickets(id_solicitante);

CREATE INDEX IF NOT EXISTS idx_ticket_responsable
ON tickets(id_responsable);

CREATE INDEX IF NOT EXISTS idx_ticket_prioridad
ON tickets(id_prioridad);

CREATE INDEX IF NOT EXISTS idx_ticket_estado
ON tickets(estado);

CREATE INDEX IF NOT EXISTS idx_ticket_folio
ON tickets(folio);

CREATE INDEX IF NOT EXISTS idx_equipo_area
ON equipos(id_area);

COMMIT;

-- =====================================================
-- 9. VERIFICAR TABLAS DEL SPRINT 2
-- =====================================================

SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;

INSERT INTO areas (nombre, descripcion)
VALUES
('Sistemas', 'Area de tecnologia'),
('Administracion', 'Area administrativa'),
('Produccion', 'Area de produccion'),
('Mantenimiento', 'Area de mantenimiento')
ON CONFLICT (nombre) DO NOTHING;


INSERT INTO categorias_equipo (nombre, descripcion)
VALUES
('Computadores', 'Equipos de computo'),
('Impresoras', 'Equipos de impresion'),
('Maquinaria', 'Equipos industriales'),
('Redes', 'Equipos de conectividad')
ON CONFLICT (nombre) DO NOTHING;


-- ============================================================
-- PROYECTO: Proyecto_IngSoft
-- SPRINT 3: ATENCION Y SEGUIMIENTO
-- HISTORIAS: HU-07, HU-08, HU-09
-- POSTGRESQL 18
--
-- Requiere haber ejecutado antes los scripts de los Sprints 1 y 2.
-- Es re-ejecutable (idempotente).
--
-- CONTEXTO DESDE LA APLICACION (Flask)
-- Dentro de la MISMA transaccion que hace el UPDATE, usar:
--   SELECT set_config('app.usuario_id', '<id_usuario>', true);
--   SELECT set_config('app.motivo_asignacion', '<motivo>', true);  -- reasignaciones
--   SELECT set_config('app.motivo_estado', '<motivo>', true);      -- espera, cancelacion, duplicado
-- El tercer parametro "true" limita el valor a la transaccion actual.
-- ============================================================

BEGIN;

-- ============================================================
-- 1. ACTUALIZAR TABLA TICKETS
-- ============================================================

-- Cambiar el estado anterior Abierto por Registrado.
UPDATE tickets
SET estado = 'Registrado'
WHERE LOWER(estado) = 'abierto';

ALTER TABLE tickets
ALTER COLUMN estado SET DEFAULT 'Registrado';

-- Relacion con el ticket que continuara la atencion (duplicados)
-- y justificacion de cancelacion.
ALTER TABLE tickets
ADD COLUMN IF NOT EXISTS duplicado_de_ticket_id INTEGER,
ADD COLUMN IF NOT EXISTS motivo_cancelacion TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_ticket_duplicado'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_duplicado
        FOREIGN KEY (duplicado_de_ticket_id)
        REFERENCES tickets(id_ticket);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_ticket_no_duplicado_a_si_mismo'
    ) THEN
        ALTER TABLE tickets
        ADD CONSTRAINT chk_ticket_no_duplicado_a_si_mismo
        CHECK (
            duplicado_de_ticket_id IS NULL
            OR duplicado_de_ticket_id <> id_ticket
        );
    END IF;
END $$;


-- Funcion generica para proteger tablas de historial
-- (no se permite modificar ni borrar registros).

CREATE OR REPLACE FUNCTION fn_bloquear_modificacion_historial()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION
    'Los registros de % no pueden modificarse ni eliminarse', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;


-- ============================================================
-- 2. HU-07: CLASIFICACION Y HISTORIAL DE ASIGNACIONES
-- ============================================================
-- La clasificacion usa los catalogos del Sprint 2:
-- tickets.id_tipo (tipos_solicitud) y tickets.id_prioridad (prioridades).

CREATE TABLE IF NOT EXISTS ticket_asignaciones (
    id_asignacion BIGSERIAL PRIMARY KEY,

    id_ticket INTEGER NOT NULL,
    id_usuario_asignador INTEGER,
    id_responsable_anterior INTEGER,
    id_responsable_nuevo INTEGER NOT NULL,

    motivo TEXT NOT NULL,

    fecha_asignacion TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_asignacion_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_asignador
        FOREIGN KEY (id_usuario_asignador)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT fk_responsable_anterior
        FOREIGN KEY (id_responsable_anterior)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT fk_responsable_nuevo
        FOREIGN KEY (id_responsable_nuevo)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_motivo_asignacion
        CHECK (LENGTH(TRIM(motivo)) > 0)
);

-- Guardar las asignaciones que ya existan antes del Sprint 3.
INSERT INTO ticket_asignaciones (
    id_ticket,
    id_responsable_anterior,
    id_responsable_nuevo,
    motivo
)
SELECT
    t.id_ticket,
    NULL,
    t.id_responsable,
    'Asignación registrada antes del Sprint 3'
FROM tickets t
WHERE t.id_responsable IS NOT NULL
AND NOT EXISTS (
    SELECT 1
    FROM ticket_asignaciones a
    WHERE a.id_ticket = t.id_ticket
);

-- Registro automatico de asignaciones y reasignaciones.
CREATE OR REPLACE FUNCTION fn_registrar_asignacion()
RETURNS TRIGGER AS $$
DECLARE
    v_motivo TEXT;
    v_usuario INTEGER;
    v_activo BOOLEAN;
BEGIN
    IF TG_OP = 'INSERT' THEN

        IF NEW.id_responsable IS NULL THEN
            RETURN NEW;
        END IF;

        v_motivo := 'Asignación inicial';

    ELSE

        IF NEW.id_responsable IS NOT DISTINCT FROM OLD.id_responsable THEN
            RETURN NEW;
        END IF;

        IF NEW.id_responsable IS NULL THEN
            RAISE EXCEPTION
            'El ticket no puede quedar sin responsable mediante una reasignación';
        END IF;

        v_motivo := NULLIF(
            TRIM(current_setting('app.motivo_asignacion', TRUE)), ''
        );

        IF OLD.id_responsable IS NOT NULL
           AND v_motivo IS NULL THEN
            RAISE EXCEPTION
            'La reasignación requiere un motivo';
        END IF;

        IF v_motivo IS NULL THEN
            v_motivo := 'Asignación inicial';
        END IF;

    END IF;

    SELECT estado
    INTO v_activo
    FROM usuarios
    WHERE id_usuario = NEW.id_responsable;

    IF NOT FOUND OR v_activo IS NOT TRUE THEN
        RAISE EXCEPTION
        'El responsable debe ser un usuario activo';
    END IF;

    v_usuario := NULLIF(
        current_setting('app.usuario_id', TRUE), ''
    )::INTEGER;

    INSERT INTO ticket_asignaciones (
        id_ticket,
        id_usuario_asignador,
        id_responsable_anterior,
        id_responsable_nuevo,
        motivo
    )
    VALUES (
        NEW.id_ticket,
        v_usuario,
        CASE
            WHEN TG_OP = 'UPDATE' THEN OLD.id_responsable
            ELSE NULL
        END,
        NEW.id_responsable,
        v_motivo
    );

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_asignacion_inicial
ON tickets;

CREATE TRIGGER trg_asignacion_inicial
AFTER INSERT ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_registrar_asignacion();


DROP TRIGGER IF EXISTS trg_historial_reasignacion
ON tickets;

CREATE TRIGGER trg_historial_reasignacion
AFTER UPDATE OF id_responsable ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_registrar_asignacion();


-- El historial de asignaciones no se modifica ni se borra.
DROP TRIGGER IF EXISTS trg_proteger_asignaciones
ON ticket_asignaciones;

CREATE TRIGGER trg_proteger_asignaciones
BEFORE UPDATE OR DELETE ON ticket_asignaciones
FOR EACH ROW
EXECUTE FUNCTION fn_bloquear_modificacion_historial();


-- ============================================================
-- 3. HU-08: ESTADOS, HISTORIAL Y TIEMPOS
-- ============================================================

CREATE TABLE IF NOT EXISTS ticket_historial_estados (
    id_historial BIGSERIAL PRIMARY KEY,

    id_ticket INTEGER NOT NULL,

    estado_anterior VARCHAR(30),
    estado_nuevo VARCHAR(30) NOT NULL,

    motivo TEXT,

    id_ticket_relacionado INTEGER,

    id_usuario INTEGER,

    fecha_cambio TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_historial_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_historial_ticket_relacionado
        FOREIGN KEY (id_ticket_relacionado)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_historial_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario)
);

-- Por si la tabla ya existia de una ejecucion anterior.
ALTER TABLE ticket_historial_estados
ADD COLUMN IF NOT EXISTS id_usuario INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_historial_usuario'
    ) THEN
        ALTER TABLE ticket_historial_estados
        ADD CONSTRAINT fk_historial_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario);
    END IF;
END $$;


-- Conservar el estado actual de los tickets existentes.
INSERT INTO ticket_historial_estados (
    id_ticket,
    estado_anterior,
    estado_nuevo,
    motivo,
    fecha_cambio
)
SELECT
    t.id_ticket,
    NULL,
    t.estado,
    'Estado registrado antes del Sprint 3',
    COALESCE(t.fecha_actualizacion, t.fecha_creacion, CURRENT_TIMESTAMP)
FROM tickets t
WHERE NOT EXISTS (
    SELECT 1
    FROM ticket_historial_estados h
    WHERE h.id_ticket = t.id_ticket
);


-- Periodos en que el equipo estuvo fuera de servicio por el ticket.
-- Se abre desde la aplicacion (INSERT) y se cierra automaticamente
-- cuando el ticket llega a Resuelto, Cerrado, Cancelado o Duplicado.
CREATE TABLE IF NOT EXISTS ticket_periodos_fuera_servicio (
    id_periodo BIGSERIAL PRIMARY KEY,

    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,

    fecha_inicio TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP,
    fecha_fin TIMESTAMP,

    motivo TEXT NOT NULL,

    CONSTRAINT fk_fuera_servicio_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_fuera_servicio_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_fuera_servicio_fechas
        CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio),

    CONSTRAINT chk_fuera_servicio_motivo
        CHECK (LENGTH(TRIM(motivo)) > 0)
);

-- Solo un periodo abierto por ticket.
CREATE UNIQUE INDEX IF NOT EXISTS uq_fuera_servicio_abierto
ON ticket_periodos_fuera_servicio(id_ticket)
WHERE fecha_fin IS NULL;


-- Validacion de estados y transiciones.
CREATE OR REPLACE FUNCTION fn_validar_estado_ticket()
RETURNS TRIGGER AS $$
DECLARE
    v_motivo TEXT;
    v_estado_destino VARCHAR(30);
    v_cambia BOOLEAN;
BEGIN

    IF NEW.estado NOT IN (
        'Registrado',
        'Asignado',
        'En_atencion',
        'En_espera',
        'Resuelto',
        'Cerrado',
        'Cancelado',
        'Duplicado'
    ) THEN
        RAISE EXCEPTION
        'El estado indicado no es válido';
    END IF;

    IF TG_OP = 'INSERT' THEN
        v_cambia := TRUE;

        IF NEW.estado <> 'Registrado' THEN
            RAISE EXCEPTION
            'Un ticket nuevo debe iniciar en estado Registrado';
        END IF;
    ELSE
        v_cambia := NEW.estado IS DISTINCT FROM OLD.estado;
    END IF;

    v_motivo := NULLIF(
        TRIM(current_setting('app.motivo_estado', TRUE)), ''
    );

    IF TG_OP = 'UPDATE' AND v_cambia THEN

        IF NOT (
            (OLD.estado = 'Registrado'
                AND NEW.estado IN ('Asignado', 'Cancelado', 'Duplicado'))

            OR (OLD.estado = 'Asignado'
                AND NEW.estado IN ('En_atencion', 'Cancelado', 'Duplicado'))

            OR (OLD.estado = 'En_atencion'
                AND NEW.estado IN ('En_espera', 'Resuelto', 'Cancelado', 'Duplicado'))

            OR (OLD.estado = 'En_espera'
                AND NEW.estado IN ('En_atencion', 'Resuelto', 'Cancelado', 'Duplicado'))

            OR (OLD.estado = 'Resuelto'
                AND NEW.estado = 'Cerrado')
        ) THEN
            RAISE EXCEPTION
            'Transición de estado no permitida: % -> %',
            OLD.estado, NEW.estado;
        END IF;

    END IF;

    -- Para atender un ticket se necesita responsable.
    IF v_cambia
       AND NEW.estado IN ('Asignado', 'En_atencion', 'En_espera',
                          'Resuelto', 'Cerrado')
       AND NEW.id_responsable IS NULL
    THEN
        RAISE EXCEPTION
        'El ticket debe tener un responsable para pasar a %', NEW.estado;
    END IF;

    -- Las esperas, cancelaciones y duplicados requieren motivo.
    IF v_cambia AND NEW.estado IN ('En_espera', 'Cancelado', 'Duplicado') THEN
        IF v_motivo IS NULL THEN
            RAISE EXCEPTION
            'Debe indicar el motivo del cambio de estado';
        END IF;
    END IF;

    -- Conservar la justificacion de una cancelacion.
    IF v_cambia AND NEW.estado = 'Cancelado' THEN
        NEW.motivo_cancelacion := v_motivo;
    END IF;

    -- Un duplicado debe relacionarse con otro ticket que continue la atencion.
    IF NEW.estado = 'Duplicado' THEN
        IF NEW.duplicado_de_ticket_id IS NULL THEN
            RAISE EXCEPTION
            'Debe indicar el ticket que continuará la atención';
        END IF;

        IF NEW.duplicado_de_ticket_id = NEW.id_ticket THEN
            RAISE EXCEPTION
            'Un ticket no puede ser duplicado de sí mismo';
        END IF;

        SELECT estado
        INTO v_estado_destino
        FROM tickets
        WHERE id_ticket = NEW.duplicado_de_ticket_id;

        IF v_estado_destino IN ('Duplicado', 'Cancelado') THEN
            RAISE EXCEPTION
            'El ticket que continuará la atención no puede estar % ',
            v_estado_destino;
        END IF;
    ELSIF NEW.duplicado_de_ticket_id IS NOT NULL THEN
        RAISE EXCEPTION
        'Solo un ticket en estado Duplicado puede relacionarse con otro ticket';
    END IF;

    NEW.fecha_actualizacion := CURRENT_TIMESTAMP;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_validar_estado_ticket
ON tickets;

CREATE TRIGGER trg_validar_estado_ticket
BEFORE INSERT OR UPDATE OF estado, duplicado_de_ticket_id
ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_validar_estado_ticket();


-- Registro automatico de cada cambio de estado.
CREATE OR REPLACE FUNCTION fn_historial_estado_ticket()
RETURNS TRIGGER AS $$
DECLARE
    v_motivo TEXT;
    v_usuario INTEGER;
BEGIN

    v_usuario := NULLIF(
        current_setting('app.usuario_id', TRUE), ''
    )::INTEGER;

    IF TG_OP = 'INSERT' THEN

        INSERT INTO ticket_historial_estados (
            id_ticket,
            estado_anterior,
            estado_nuevo,
            motivo,
            id_ticket_relacionado,
            id_usuario
        )
        VALUES (
            NEW.id_ticket,
            NULL,
            NEW.estado,
            'Registro inicial del ticket',
            NEW.duplicado_de_ticket_id,
            v_usuario
        );

    ELSIF NEW.estado IS DISTINCT FROM OLD.estado THEN

        v_motivo := NULLIF(
            TRIM(current_setting('app.motivo_estado', TRUE)), ''
        );

        INSERT INTO ticket_historial_estados (
            id_ticket,
            estado_anterior,
            estado_nuevo,
            motivo,
            id_ticket_relacionado,
            id_usuario
        )
        VALUES (
            NEW.id_ticket,
            OLD.estado,
            NEW.estado,
            v_motivo,
            NEW.duplicado_de_ticket_id,
            v_usuario
        );

        -- Al terminar la atencion se cierra el periodo fuera de servicio.
        IF NEW.estado IN ('Resuelto', 'Cerrado', 'Cancelado', 'Duplicado') THEN
            UPDATE ticket_periodos_fuera_servicio
            SET fecha_fin = CURRENT_TIMESTAMP
            WHERE id_ticket = NEW.id_ticket
            AND fecha_fin IS NULL;
        END IF;

    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_historial_estado_inicial
ON tickets;

CREATE TRIGGER trg_historial_estado_inicial
AFTER INSERT ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_historial_estado_ticket();


DROP TRIGGER IF EXISTS trg_historial_estado_actualizacion
ON tickets;

CREATE TRIGGER trg_historial_estado_actualizacion
AFTER UPDATE OF estado ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_historial_estado_ticket();


-- El historial de estados no se modifica ni se borra.
DROP TRIGGER IF EXISTS trg_proteger_historial_estados
ON ticket_historial_estados;

CREATE TRIGGER trg_proteger_historial_estados
BEFORE UPDATE OR DELETE ON ticket_historial_estados
FOR EACH ROW
EXECUTE FUNCTION fn_bloquear_modificacion_historial();


-- ============================================================
-- 4. HU-09: TABLA DE COMENTARIOS
-- ============================================================

CREATE TABLE IF NOT EXISTS ticket_comentarios (
    id_comentario BIGSERIAL PRIMARY KEY,

    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,

    comentario TEXT NOT NULL,

    fecha_creacion TIMESTAMP NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_comentario_ticket
        FOREIGN KEY (id_ticket)
        REFERENCES tickets(id_ticket),

    CONSTRAINT fk_comentario_usuario
        FOREIGN KEY (id_usuario)
        REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_comentario_no_vacio
        CHECK (LENGTH(TRIM(comentario)) > 0)
);


-- Proteger ticket, autor y fecha de los comentarios.
CREATE OR REPLACE FUNCTION fn_proteger_comentario()
RETURNS TRIGGER AS $$
BEGIN

    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION
        'Los comentarios no pueden eliminarse';
    END IF;

    IF NEW.id_ticket IS DISTINCT FROM OLD.id_ticket THEN
        RAISE EXCEPTION
        'No se puede cambiar el ticket del comentario';
    END IF;

    IF NEW.id_usuario IS DISTINCT FROM OLD.id_usuario THEN
        RAISE EXCEPTION
        'No se puede modificar el autor del comentario';
    END IF;

    IF NEW.fecha_creacion IS DISTINCT FROM OLD.fecha_creacion THEN
        RAISE EXCEPTION
        'No se puede modificar la fecha del comentario';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_proteger_comentario
ON ticket_comentarios;

CREATE TRIGGER trg_proteger_comentario
BEFORE UPDATE OR DELETE ON ticket_comentarios
FOR EACH ROW
EXECUTE FUNCTION fn_proteger_comentario();


-- ============================================================
-- 5. HU-09: ACTUALIZAR EVIDENCIAS
-- ============================================================

-- Relacionar opcionalmente una evidencia con un comentario.
ALTER TABLE ticket_evidencias
ADD COLUMN IF NOT EXISTS id_comentario BIGINT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_evidencia_comentario'
    ) THEN
        ALTER TABLE ticket_evidencias
        ADD CONSTRAINT fk_evidencia_comentario
        FOREIGN KEY (id_comentario)
        REFERENCES ticket_comentarios(id_comentario);
    END IF;

    -- Limite de 10 MB (ya existe desde el Sprint 2).
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_tamano_archivo'
    ) THEN
        ALTER TABLE ticket_evidencias
        ADD CONSTRAINT chk_tamano_archivo
        CHECK (
            tamano_bytes > 0
            AND tamano_bytes <= 10485760
        );
    END IF;
END $$;


-- ============================================================
-- 6. VALIDAR PARTICIPANTES AUTORIZADOS
-- ============================================================
-- Pueden comentar o adjuntar evidencias:
--   - el creador del ticket,
--   - el solicitante del ticket,
--   - el responsable actual,
--   - los participantes registrados,
--   - los administradores activos.
-- En todos los casos el usuario debe estar activo.

CREATE OR REPLACE FUNCTION fn_validar_participante_ticket()
RETURNS TRIGGER AS $$
DECLARE
    v_autorizado BOOLEAN;
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM usuarios
        WHERE id_usuario = NEW.id_usuario
        AND estado = TRUE
    ) THEN
        RAISE EXCEPTION
        'El usuario debe estar activo';
    END IF;

    SELECT EXISTS (
        SELECT 1
        FROM tickets t
        WHERE t.id_ticket = NEW.id_ticket
        AND (
            t.creado_por = NEW.id_usuario

            OR t.id_solicitante = NEW.id_usuario

            OR t.id_responsable = NEW.id_usuario

            OR EXISTS (
                SELECT 1
                FROM ticket_participantes tp
                WHERE tp.id_ticket = NEW.id_ticket
                AND tp.id_usuario = NEW.id_usuario
            )

            OR EXISTS (
                SELECT 1
                FROM usuarios u
                JOIN roles r ON r.id_rol = u.id_rol
                WHERE u.id_usuario = NEW.id_usuario
                AND r.nombre = 'Administrador'
            )
        )
    )
    INTO v_autorizado;

    IF NOT v_autorizado THEN
        RAISE EXCEPTION
        'El usuario no está autorizado para participar en este ticket';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_validar_comentario
ON ticket_comentarios;

CREATE TRIGGER trg_validar_comentario
BEFORE INSERT ON ticket_comentarios
FOR EACH ROW
EXECUTE FUNCTION fn_validar_participante_ticket();


DROP TRIGGER IF EXISTS trg_validar_evidencia
ON ticket_evidencias;

CREATE TRIGGER trg_validar_evidencia
BEFORE INSERT OR UPDATE OF id_ticket, id_usuario ON ticket_evidencias
FOR EACH ROW
EXECUTE FUNCTION fn_validar_participante_ticket();


DROP TRIGGER IF EXISTS trg_validar_fuera_servicio
ON ticket_periodos_fuera_servicio;

CREATE TRIGGER trg_validar_fuera_servicio
BEFORE INSERT ON ticket_periodos_fuera_servicio
FOR EACH ROW
EXECUTE FUNCTION fn_validar_participante_ticket();


-- Validar que el comentario asociado pertenezca al mismo ticket.
CREATE OR REPLACE FUNCTION fn_validar_evidencia_comentario()
RETURNS TRIGGER AS $$
BEGIN

    IF NEW.id_comentario IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
           FROM ticket_comentarios c
           WHERE c.id_comentario = NEW.id_comentario
           AND c.id_ticket = NEW.id_ticket
       )
    THEN
        RAISE EXCEPTION
        'El comentario no pertenece al ticket indicado';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS trg_evidencia_comentario
ON ticket_evidencias;

CREATE TRIGGER trg_evidencia_comentario
BEFORE INSERT OR UPDATE OF id_comentario, id_ticket
ON ticket_evidencias
FOR EACH ROW
EXECUTE FUNCTION fn_validar_evidencia_comentario();


-- ============================================================
-- 7. VISTAS DE CONSULTA
-- ============================================================

-- Seguimiento cronologico del ticket: comentarios, evidencias,
-- cambios de estado y asignaciones en una sola linea de tiempo.
-- Uso: SELECT * FROM vw_ticket_seguimiento WHERE id_ticket = X;
CREATE OR REPLACE VIEW vw_ticket_seguimiento AS
SELECT
    c.id_ticket,
    c.fecha_creacion AS fecha,
    'Comentario'::TEXT AS tipo,
    c.id_usuario,
    c.comentario AS detalle
FROM ticket_comentarios c

UNION ALL

SELECT
    e.id_ticket,
    e.fecha_subida,
    'Evidencia',
    e.id_usuario,
    e.nombre_archivo
FROM ticket_evidencias e

UNION ALL

SELECT
    h.id_ticket,
    h.fecha_cambio,
    'Estado',
    h.id_usuario,
    COALESCE(h.estado_anterior, '-') || ' -> ' || h.estado_nuevo
        || COALESCE(' (' || h.motivo || ')', '')
FROM ticket_historial_estados h

UNION ALL

SELECT
    a.id_ticket,
    a.fecha_asignacion,
    'Asignación',
    a.id_usuario_asignador,
    'Responsable: ' || COALESCE(a.id_responsable_anterior::TEXT, '-')
        || ' -> ' || a.id_responsable_nuevo::TEXT
        || ' (' || a.motivo || ')'
FROM ticket_asignaciones a;


-- Tiempos por ticket: atencion, espera y fuera de servicio.
-- Los tramos abiertos se calculan hasta el momento de la consulta.
CREATE OR REPLACE VIEW vw_tiempos_ticket AS
WITH tramos AS (
    SELECT
        h.id_ticket,
        h.estado_nuevo AS estado,
        h.fecha_cambio AS inicio,
        LEAD(h.fecha_cambio) OVER (
            PARTITION BY h.id_ticket
            ORDER BY h.fecha_cambio, h.id_historial
        ) AS fin
    FROM ticket_historial_estados h
)
SELECT
    t.id_ticket,
    t.folio,
    t.titulo,
    t.estado,

    COALESCE(SUM(COALESCE(tr.fin, CURRENT_TIMESTAMP) - tr.inicio)
        FILTER (WHERE tr.estado = 'En_atencion'), INTERVAL '0')
        AS tiempo_atencion,

    COALESCE(SUM(COALESCE(tr.fin, CURRENT_TIMESTAMP) - tr.inicio)
        FILTER (WHERE tr.estado = 'En_espera'), INTERVAL '0')
        AS tiempo_espera,

    (
        SELECT COALESCE(
            SUM(COALESCE(p.fecha_fin, CURRENT_TIMESTAMP) - p.fecha_inicio),
            INTERVAL '0')
        FROM ticket_periodos_fuera_servicio p
        WHERE p.id_ticket = t.id_ticket
    ) AS tiempo_fuera_servicio

FROM tickets t
LEFT JOIN tramos tr ON tr.id_ticket = t.id_ticket
GROUP BY t.id_ticket, t.folio, t.titulo, t.estado;


-- ============================================================
-- 8. PERMISOS NUEVOS DEL SPRINT 3
-- ============================================================

INSERT INTO permisos (nombre, descripcion)
VALUES
(
    'clasificar_tickets',
    'Clasificar tickets por tipo y prioridad'
),
(
    'asignar_tickets',
    'Asignar y reasignar responsables de tickets'
),
(
    'cambiar_estado_tickets',
    'Actualizar estados de tickets mediante transiciones válidas'
),
(
    'registrar_comentarios',
    'Registrar comentarios en los tickets autorizados'
),
(
    'gestionar_evidencias',
    'Adjuntar y consultar evidencias autorizadas'
),
(
    'consultar_historial_tickets',
    'Consultar historial de asignaciones y estados'
)
ON CONFLICT (nombre) DO NOTHING;


-- Administrador: todos los permisos nuevos.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
AND p.nombre IN (
    'clasificar_tickets',
    'asignar_tickets',
    'cambiar_estado_tickets',
    'registrar_comentarios',
    'gestionar_evidencias',
    'consultar_historial_tickets'
)
ON CONFLICT DO NOTHING;


-- Responsable: atencion, comentarios y seguimiento.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
CROSS JOIN permisos p
WHERE r.nombre = 'Responsable'
AND p.nombre IN (
    'cambiar_estado_tickets',
    'registrar_comentarios',
    'gestionar_evidencias',
    'consultar_historial_tickets'
)
ON CONFLICT DO NOTHING;


-- Solicitante: comentarios y evidencias en sus tickets.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r
CROSS JOIN permisos p
WHERE r.nombre = 'Solicitante'
AND p.nombre IN (
    'registrar_comentarios',
    'gestionar_evidencias'
)
ON CONFLICT DO NOTHING;


-- ============================================================
-- 9. INDICES PARA MEJORAR LAS CONSULTAS
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_asignaciones_ticket
ON ticket_asignaciones(id_ticket);

CREATE INDEX IF NOT EXISTS idx_asignaciones_responsable
ON ticket_asignaciones(id_responsable_nuevo);

CREATE INDEX IF NOT EXISTS idx_asignaciones_fecha
ON ticket_asignaciones(fecha_asignacion);

CREATE INDEX IF NOT EXISTS idx_historial_ticket
ON ticket_historial_estados(id_ticket);

CREATE INDEX IF NOT EXISTS idx_historial_fecha
ON ticket_historial_estados(fecha_cambio);

CREATE INDEX IF NOT EXISTS idx_comentarios_ticket
ON ticket_comentarios(id_ticket, fecha_creacion);

CREATE INDEX IF NOT EXISTS idx_evidencias_ticket
ON ticket_evidencias(id_ticket);

CREATE INDEX IF NOT EXISTS idx_evidencias_comentario
ON ticket_evidencias(id_comentario);

CREATE INDEX IF NOT EXISTS idx_ticket_duplicado
ON tickets(duplicado_de_ticket_id);

CREATE INDEX IF NOT EXISTS idx_fuera_servicio_ticket
ON ticket_periodos_fuera_servicio(id_ticket);


-- ============================================================
-- 10. FINALIZAR ACTUALIZACION
-- ============================================================

COMMIT;


-- =====================================================================
-- EXTENSIONES DEL PROYECTO (no vienen en el SQL del equipo)
-- Son idempotentes.
-- =====================================================================

-- HU-07: categoria del mantenimiento (Correctiva, Preventiva, Mejora)
ALTER TABLE tickets ADD COLUMN IF NOT EXISTS categoria VARCHAR(30);

-- HU-04: permisos de equipos y catalogos
INSERT INTO permisos (nombre, descripcion) VALUES
    ('consultar_equipos', 'Consultar equipos activos del inventario'),
    ('gestionar_catalogos', 'Administrar catalogos y equipos (HU-04)')
ON CONFLICT (nombre) DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
  AND p.nombre IN ('consultar_equipos', 'gestionar_catalogos')
ON CONFLICT DO NOTHING;

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre IN ('Solicitante', 'Responsable')
  AND p.nombre = 'consultar_equipos'
ON CONFLICT DO NOTHING;
