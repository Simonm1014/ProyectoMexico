-- =====================================================================
-- PROYECTO: Proyecto_IngSoft - esquema completo (Sprint 1 + 2 + 3 + 4)
-- PostgreSQL 16+ (probado también con el motor del Sprint: 18)
--
-- Contenido: Proyecto_IngSoft_Sprint1-2-3.sql del equipo, SIN CAMBIOS, las
-- "EXTENSIONES DEL PROYECTO" (lo que la aplicación usa y ese SQL no trae), el
-- script del Sprint 4 (HU-10, HU-11, HU-12) y, al final, las "EXTENSIONES DEL
-- SPRINT 4" que mantienen compatibles las funciones ya entregadas (HU-05, HU-07)
-- y dan acceso al historial (HU-11) a todos los participantes.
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


-- =====================================================================
-- PROYECTO: Proyecto_IngSoft
-- SPRINT 4: CIERRE, HISTORIAL Y PANEL  (HU-10, HU-11, HU-12)
-- + ENDURECIMIENTO DE SEGURIDAD DE TODA LA BASE DE DATOS
-- PostgreSQL 16+  (usa security_invoker en vistas, disponible desde la 15)
--
-- Requiere haber ejecutado antes los scripts de los Sprints 1, 2 y 3.
-- NO borra ni modifica datos existentes: solo AGREGA tablas, columnas,
-- funciones, triggers, vistas, permisos y politicas. Es re-ejecutable
-- (idempotente) y atomico: si algo falla, no se aplica nada (BEGIN/COMMIT).
--
-- ---------------------------------------------------------------------
-- CONTRATO CON LA APLICACION (Flask)
-- ---------------------------------------------------------------------
-- En CADA transaccion que escriba o consulte informacion protegida:
--   SELECT set_config('app.usuario_id', '<id_usuario>', true);
--   SELECT set_config('app.motivo_estado', '<motivo>', true);      -- espera, cancelacion, duplicado
--   SELECT set_config('app.motivo_asignacion', '<motivo>', true);  -- reasignaciones
-- Sin app.usuario_id la BD rechaza las operaciones sensibles (ver seccion 1,
-- clave 'seguridad.exigir_contexto_usuario').
--
-- Flujo HU-10 (en una sola transaccion):
--   1) INSERT INTO ticket_resoluciones (...)            -- ticket En_atencion / En_espera
--   2) UPDATE tickets SET estado = 'Resuelto' ...        -- exige la resolucion del paso 1
--   3) UPDATE tickets SET estado = 'Cerrado' ...         -- confirma el cierre (solicitante/admin)
--   Si el problema reaparece: INSERT INTO tickets (..., reincidencia_de_ticket_id = <id cerrado>)
--
-- Seguridad por filas (RLS): las politicas se aplican a todo rol que NO sea
-- propietario/superusuario. Para activarlas en la aplicacion, conectar Flask con
-- un rol miembro de rol_app_tickets (ver seccion 13). El propietario las omite.
-- =====================================================================

BEGIN;

-- ============================================================
-- 0. REGISTRO DE VERSIONES Y CONFIGURACION
-- ============================================================

CREATE TABLE IF NOT EXISTS registro_versiones_esquema (
    version VARCHAR(20) PRIMARY KEY,
    descripcion TEXT NOT NULL,
    fecha_aplicacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS app_configuracion (
    clave VARCHAR(100) PRIMARY KEY,
    valor VARCHAR(200) NOT NULL,
    descripcion TEXT
);

INSERT INTO app_configuracion (clave, valor, descripcion) VALUES
('seguridad.exigir_contexto_usuario', 'true',
 'Si es true, la BD rechaza operaciones sensibles cuando la transaccion no define app.usuario_id'),
('panel.dias_proximo_preventivo', '7',
 'Dias de anticipacion para considerar un mantenimiento preventivo como proximo'),
('panel.dias_sin_actualizar', '7',
 'Dias sin actividad para marcar un ticket abierto como desatendido'),
('acceso.max_intentos_fallidos', '5',
 'Intentos fallidos consecutivos antes de bloquear temporalmente el acceso'),
('acceso.minutos_bloqueo', '15',
 'Minutos de bloqueo tras superar los intentos fallidos')
ON CONFLICT (clave) DO NOTHING;


-- ============================================================
-- 1. PERMISOS NUEVOS (incluye gestionar_catalogos / gestionar_equipos)
-- ============================================================

INSERT INTO permisos (nombre, descripcion) VALUES
('gestionar_catalogos',        'Administrar catalogos: areas, categorias, tipos y prioridades (HU-04)'),
('gestionar_equipos',          'Registrar, actualizar y desactivar equipos del inventario (HU-04)'),
('resolver_tickets',           'Registrar la resolucion de un ticket (con o sin solucion) (HU-10)'),
('confirmar_cierre_tickets',   'Confirmar el cierre de un ticket resuelto (HU-10)'),
('crear_atencion_relacionada', 'Crear una nueva atencion relacionada con un ticket cerrado (HU-10)'),
('ver_panel',                  'Consultar el panel de resumen de tickets (HU-12)'),
('exportar_tickets',           'Exportar la informacion autorizada de tickets en CSV (HU-12)'),
('consultar_auditoria',        'Consultar la bitacora de auditoria y los registros de acceso')
ON CONFLICT (nombre) DO NOTHING;

-- Administrador: todos los permisos de gestion y consulta nuevos.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Administrador'
ON CONFLICT DO NOTHING;

-- Responsable: resuelve, abre nuevas atenciones relacionadas y ve su panel.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Responsable'
  AND p.nombre IN ('resolver_tickets', 'crear_atencion_relacionada',
                   'ver_panel', 'exportar_tickets')
ON CONFLICT DO NOTHING;

-- Solicitante: confirma el cierre de sus tickets y abre atenciones relacionadas.
INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE r.nombre = 'Solicitante'
  AND p.nombre IN ('confirmar_cierre_tickets', 'crear_atencion_relacionada')
ON CONFLICT DO NOTHING;

-- Catalogos, equipos, usuarios, roles y auditoria: SOLO administrador
-- (no se otorgan a Solicitante ni Responsable en ningun punto de este script).


-- ============================================================
-- 2. FUNCIONES DE CONTEXTO Y AUTORIZACION
-- ============================================================
-- Todas son SECURITY DEFINER con search_path fijo para que no puedan
-- ser desviadas con objetos homonimos creados por otro usuario.

CREATE OR REPLACE FUNCTION fn_config_valor(p_clave TEXT, p_defecto TEXT DEFAULT NULL)
RETURNS TEXT
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT COALESCE(
        (SELECT c.valor FROM app_configuracion c WHERE c.clave = p_clave),
        p_defecto);
$$;

-- Usuario activo del contexto, o NULL (nunca lanza error). Para RLS y consultas.
CREATE OR REPLACE FUNCTION fn_usuario_actual()
RETURNS INTEGER
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_txt TEXT;
BEGIN
    v_txt := NULLIF(TRIM(current_setting('app.usuario_id', TRUE)), '');

    IF v_txt IS NULL OR v_txt !~ '^[0-9]{1,9}$' THEN
        RETURN NULL;
    END IF;

    RETURN (SELECT u.id_usuario
            FROM usuarios u
            WHERE u.id_usuario = v_txt::INTEGER
              AND u.estado = TRUE);
END;
$$;

-- Usuario del contexto para triggers. Exige contexto si la configuracion lo indica.
CREATE OR REPLACE FUNCTION fn_usuario_contexto(p_exigir BOOLEAN DEFAULT TRUE)
RETURNS INTEGER
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_txt TEXT;
    v_id INTEGER;
BEGIN
    v_txt := NULLIF(TRIM(current_setting('app.usuario_id', TRUE)), '');

    IF v_txt IS NULL THEN
        IF p_exigir
           AND fn_config_valor('seguridad.exigir_contexto_usuario', 'true') = 'true' THEN
            RAISE EXCEPTION
            'Se requiere identificar al usuario de la operación (set_config app.usuario_id)'
            USING ERRCODE = '28000',
                  HINT = 'Ejecute SELECT set_config(''app.usuario_id'', ''<id>'', true) en la misma transacción';
        END IF;
        RETURN NULL;
    END IF;

    IF v_txt !~ '^[0-9]{1,9}$' THEN
        RAISE EXCEPTION 'El identificador de usuario del contexto no es válido'
        USING ERRCODE = '28000';
    END IF;

    v_id := v_txt::INTEGER;

    IF NOT EXISTS (SELECT 1 FROM usuarios WHERE id_usuario = v_id AND estado = TRUE) THEN
        RAISE EXCEPTION 'El usuario de la operación no existe o está inactivo'
        USING ERRCODE = '28000';
    END IF;

    RETURN v_id;
END;
$$;

CREATE OR REPLACE FUNCTION fn_usuario_es_admin(p_uid INTEGER)
RETURNS BOOLEAN
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT COALESCE((
        SELECT TRUE
        FROM usuarios u
        JOIN roles r ON r.id_rol = u.id_rol
        WHERE u.id_usuario = p_uid
          AND u.estado = TRUE
          AND r.nombre = 'Administrador'
    ), FALSE);
$$;

CREATE OR REPLACE FUNCTION fn_usuario_tiene_permiso(p_uid INTEGER, p_permiso TEXT)
RETURNS BOOLEAN
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT COALESCE((
        SELECT TRUE
        FROM usuarios u
        JOIN rol_permisos rp ON rp.id_rol = u.id_rol
        JOIN permisos p ON p.id_permiso = rp.id_permiso
        WHERE u.id_usuario = p_uid
          AND u.estado = TRUE
          AND p.nombre = p_permiso
        LIMIT 1
    ), FALSE);
$$;

-- Regla "tickets propios o asignados": se evalua con los valores de la fila
-- (sirve en politicas RLS de INSERT/UPDATE/RETURNING sin releer la tabla).
CREATE OR REPLACE FUNCTION fn_puede_ver_ticket_fila(
    p_id_ticket INTEGER,
    p_creado_por INTEGER,
    p_id_solicitante INTEGER,
    p_id_responsable INTEGER,
    p_id_detectado_por INTEGER,
    p_uid INTEGER DEFAULT fn_usuario_actual()
)
RETURNS BOOLEAN
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF p_uid IS NULL THEN
        RETURN FALSE;
    END IF;

    IF NOT fn_usuario_tiene_permiso(p_uid, 'ver_tickets') THEN
        RETURN FALSE;
    END IF;

    IF fn_usuario_es_admin(p_uid) THEN
        RETURN TRUE;
    END IF;

    IF COALESCE(p_uid = ANY (ARRAY[p_creado_por, p_id_solicitante,
                                   p_id_responsable, p_id_detectado_por]), FALSE) THEN
        RETURN TRUE;
    END IF;

    RETURN EXISTS (
        SELECT 1
        FROM ticket_participantes tp
        WHERE tp.id_ticket = p_id_ticket
          AND tp.id_usuario = p_uid
    );
END;
$$;

CREATE OR REPLACE FUNCTION fn_puede_ver_ticket(
    p_id_ticket INTEGER,
    p_uid INTEGER DEFAULT fn_usuario_actual()
)
RETURNS BOOLEAN
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT COALESCE((
        SELECT fn_puede_ver_ticket_fila(t.id_ticket, t.creado_por, t.id_solicitante,
                                        t.id_responsable, t.id_detectado_por, p_uid)
        FROM tickets t
        WHERE t.id_ticket = p_id_ticket
    ), FALSE);
$$;


-- ============================================================
-- 3. HU-10: RESOLVER, CERRAR Y REABRIR
-- ============================================================

-- Nueva atencion relacionada con un ticket cerrado (el original no se toca).
ALTER TABLE tickets
ADD COLUMN IF NOT EXISTS reincidencia_de_ticket_id INTEGER;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_ticket_reincidencia') THEN
        ALTER TABLE tickets
        ADD CONSTRAINT fk_ticket_reincidencia
        FOREIGN KEY (reincidencia_de_ticket_id) REFERENCES tickets(id_ticket);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_ticket_no_reincidencia_a_si_mismo') THEN
        ALTER TABLE tickets
        ADD CONSTRAINT chk_ticket_no_reincidencia_a_si_mismo
        CHECK (reincidencia_de_ticket_id IS NULL
               OR reincidencia_de_ticket_id <> id_ticket);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_ticket_reincidencia
ON tickets(reincidencia_de_ticket_id);

-- Resolucion del ticket: con solucion, o sin solucion con justificacion
-- y lo que se intento. Una sola por ticket e inmutable.
CREATE TABLE IF NOT EXISTS ticket_resoluciones (
    id_resolucion BIGSERIAL PRIMARY KEY,

    id_ticket INTEGER NOT NULL,
    id_usuario INTEGER NOT NULL,

    tipo_resolucion VARCHAR(20) NOT NULL,

    diagnostico TEXT NOT NULL,
    solucion TEXT,
    actividades_realizadas TEXT,
    pruebas_realizadas TEXT,
    acciones_intentadas TEXT,
    justificacion TEXT,

    costo_mano_obra NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (costo_mano_obra >= 0),
    costo_repuestos NUMERIC(12,2) NOT NULL DEFAULT 0
        CHECK (costo_repuestos >= 0),
    costo_total NUMERIC(12,2)
        GENERATED ALWAYS AS (costo_mano_obra + costo_repuestos) STORED,

    fecha_resolucion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_resolucion_ticket
        FOREIGN KEY (id_ticket) REFERENCES tickets(id_ticket),

    CONSTRAINT fk_resolucion_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario),

    CONSTRAINT chk_resolucion_tipo
        CHECK (tipo_resolucion IN ('Con_solucion', 'Sin_solucion')),

    CONSTRAINT chk_resolucion_diagnostico
        CHECK (LENGTH(TRIM(diagnostico)) > 0),

    CONSTRAINT chk_resolucion_contenido
        CHECK (
            (tipo_resolucion = 'Con_solucion'
                AND LENGTH(TRIM(COALESCE(solucion, ''))) > 0)
            OR
            (tipo_resolucion = 'Sin_solucion'
                AND LENGTH(TRIM(COALESCE(justificacion, ''))) > 0
                AND LENGTH(TRIM(COALESCE(acciones_intentadas, ''))) > 0)
        )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_resolucion_ticket
ON ticket_resoluciones(id_ticket);

CREATE INDEX IF NOT EXISTS idx_resolucion_usuario
ON ticket_resoluciones(id_usuario);

-- Las evidencias pueden asociarse tambien a la resolucion y guardar su huella.
ALTER TABLE ticket_evidencias
ADD COLUMN IF NOT EXISTS id_resolucion BIGINT,
ADD COLUMN IF NOT EXISTS hash_sha256 CHAR(64);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_evidencia_resolucion') THEN
        ALTER TABLE ticket_evidencias
        ADD CONSTRAINT fk_evidencia_resolucion
        FOREIGN KEY (id_resolucion) REFERENCES ticket_resoluciones(id_resolucion);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_evidencia_hash') THEN
        ALTER TABLE ticket_evidencias
        ADD CONSTRAINT chk_evidencia_hash
        CHECK (hash_sha256 IS NULL OR hash_sha256 ~ '^[0-9a-f]{64}$');
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_evidencias_resolucion
ON ticket_evidencias(id_resolucion);

COMMENT ON COLUMN ticket_evidencias.ruta_archivo IS
'Ruta del archivo DENTRO del almacenamiento privado (nunca una URL publica). '
'La BD solo guarda la ruta: confirmar en el codigo Flask (carpeta/volumen Docker) donde se escribe realmente.';
COMMENT ON COLUMN ticket_evidencias.hash_sha256 IS
'Huella SHA-256 (hex minuscula) del archivo al subirlo; permite verificar integridad. Opcional.';

-- Validacion de la resolucion antes de guardarla.
CREATE OR REPLACE FUNCTION fn_s4_validar_resolucion()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER;
    v_actor INTEGER;
    v_estado VARCHAR(30);
    v_responsable INTEGER;
BEGIN
    v_uid := fn_usuario_contexto(TRUE);

    IF v_uid IS NOT NULL AND NEW.id_usuario <> v_uid THEN
        RAISE EXCEPTION
        'La resolución debe registrarse a nombre del usuario que realiza la operación';
    END IF;

    v_actor := COALESCE(v_uid, NEW.id_usuario);

    SELECT t.estado, t.id_responsable
    INTO v_estado, v_responsable
    FROM tickets t
    WHERE t.id_ticket = NEW.id_ticket;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El ticket indicado no existe';
    END IF;

    IF v_estado NOT IN ('En_atencion', 'En_espera') THEN
        RAISE EXCEPTION
        'Solo se puede registrar la resolución de un ticket En_atencion o En_espera (estado actual: %)',
        v_estado;
    END IF;

    IF NOT fn_usuario_tiene_permiso(v_actor, 'resolver_tickets') THEN
        RAISE EXCEPTION 'El usuario no tiene permiso para resolver tickets';
    END IF;

    IF NOT fn_usuario_es_admin(v_actor)
       AND v_actor IS DISTINCT FROM v_responsable THEN
        RAISE EXCEPTION
        'Solo el responsable asignado o un administrador puede resolver el ticket';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_resolucion ON ticket_resoluciones;
CREATE TRIGGER trg_validar_resolucion
BEFORE INSERT ON ticket_resoluciones
FOR EACH ROW
EXECUTE FUNCTION fn_s4_validar_resolucion();

-- Reutiliza la validacion de participante activo del Sprint 3.
DROP TRIGGER IF EXISTS trg_validar_participante_resolucion ON ticket_resoluciones;
CREATE TRIGGER trg_validar_participante_resolucion
BEFORE INSERT ON ticket_resoluciones
FOR EACH ROW
EXECUTE FUNCTION fn_validar_participante_ticket();

-- La evidencia asociada a una resolucion debe ser del mismo ticket.
CREATE OR REPLACE FUNCTION fn_s4_validar_evidencia_resolucion()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF NEW.id_resolucion IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
           FROM ticket_resoluciones r
           WHERE r.id_resolucion = NEW.id_resolucion
             AND r.id_ticket = NEW.id_ticket
       )
    THEN
        RAISE EXCEPTION 'La resolución no pertenece al ticket indicado';
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_evidencia_resolucion ON ticket_evidencias;
CREATE TRIGGER trg_evidencia_resolucion
BEFORE INSERT OR UPDATE OF id_resolucion, id_ticket ON ticket_evidencias
FOR EACH ROW
EXECUTE FUNCTION fn_s4_validar_evidencia_resolucion();


-- ------------------------------------------------------------
-- 3.1 Reglas del ticket al crearse
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_s4_validar_ticket_insert()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER;
    v_origen RECORD;
BEGIN
    v_uid := fn_usuario_contexto(TRUE);

    IF v_uid IS NOT NULL THEN
        IF NEW.creado_por <> v_uid AND NOT fn_usuario_es_admin(v_uid) THEN
            RAISE EXCEPTION
            'El creador del ticket debe ser el usuario que realiza la operación';
        END IF;

        IF NOT fn_usuario_tiene_permiso(v_uid, 'crear_tickets')
           AND (NEW.reincidencia_de_ticket_id IS NULL
                OR NOT fn_usuario_tiene_permiso(v_uid, 'crear_atencion_relacionada')) THEN
            RAISE EXCEPTION 'El usuario no tiene permiso para crear tickets';
        END IF;
    END IF;

    IF NEW.id_equipo IS NOT NULL
       AND NOT EXISTS (
           SELECT 1 FROM equipos e
           WHERE e.id_equipo = NEW.id_equipo AND e.estado = TRUE
       )
    THEN
        RAISE EXCEPTION 'El equipo indicado no existe o no está activo';
    END IF;

    IF NEW.reincidencia_de_ticket_id IS NOT NULL THEN

        IF v_uid IS NOT NULL
           AND NOT fn_usuario_tiene_permiso(v_uid, 'crear_atencion_relacionada') THEN
            RAISE EXCEPTION
            'El usuario no tiene permiso para crear una atención relacionada';
        END IF;

        SELECT t.estado, t.id_equipo
        INTO v_origen
        FROM tickets t
        WHERE t.id_ticket = NEW.reincidencia_de_ticket_id;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'El ticket anterior no existe';
        END IF;

        IF v_origen.estado <> 'Cerrado' THEN
            RAISE EXCEPTION
            'Solo se puede crear una atención relacionada a partir de un ticket Cerrado (estado actual: %)',
            v_origen.estado;
        END IF;

        IF v_origen.id_equipo IS NOT NULL
           AND NEW.id_equipo IS DISTINCT FROM v_origen.id_equipo THEN
            RAISE EXCEPTION
            'La nueva atención debe corresponder al mismo equipo del ticket anterior';
        END IF;

        IF v_uid IS NOT NULL
           AND NOT fn_puede_ver_ticket(NEW.reincidencia_de_ticket_id, v_uid) THEN
            RAISE EXCEPTION
            'El usuario no está autorizado sobre el ticket anterior';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_ticket_s4_insercion ON tickets;
CREATE TRIGGER trg_validar_ticket_s4_insercion
BEFORE INSERT ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_s4_validar_ticket_insert();


-- ------------------------------------------------------------
-- 3.2 Reglas del ticket al modificarse
--     (ticket cerrado inmutable, campos fijos, quien puede cambiar que)
-- ------------------------------------------------------------
-- Se nombra despues de trg_validar_estado_ticket (Sprint 3) para que
-- primero se valide la transicion y luego el actor.
CREATE OR REPLACE FUNCTION fn_s4_validar_ticket_update()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER;
    v_admin BOOLEAN;
BEGIN
    -- Estados finales: no admiten cambios ordinarios.
    IF OLD.estado IN ('Cerrado', 'Cancelado', 'Duplicado') THEN
        RAISE EXCEPTION
        'El ticket % está % y no admite modificaciones. Si el problema reaparece, cree una nueva atención relacionada',
        OLD.folio, OLD.estado;
    END IF;

    IF NEW.id_ticket IS DISTINCT FROM OLD.id_ticket
       OR NEW.folio IS DISTINCT FROM OLD.folio
       OR NEW.creado_por IS DISTINCT FROM OLD.creado_por
       OR NEW.fecha_creacion IS DISTINCT FROM OLD.fecha_creacion THEN
        RAISE EXCEPTION
        'El identificador, el folio, el creador y la fecha de creación no pueden modificarse';
    END IF;

    IF NEW.reincidencia_de_ticket_id IS DISTINCT FROM OLD.reincidencia_de_ticket_id THEN
        RAISE EXCEPTION
        'La relación con el ticket anterior solo se define al crear la nueva atención';
    END IF;

    v_uid := fn_usuario_contexto(TRUE);

    -- Sin contexto (solo si el modo estricto esta desactivado) no hay actor que validar.
    IF v_uid IS NULL THEN
        RETURN NEW;
    END IF;

    v_admin := fn_usuario_es_admin(v_uid);

    -- Clasificacion.
    IF NEW.id_tipo IS DISTINCT FROM OLD.id_tipo
       OR NEW.id_prioridad IS DISTINCT FROM OLD.id_prioridad
       OR NEW.categoria IS DISTINCT FROM OLD.categoria THEN
        IF NOT fn_usuario_tiene_permiso(v_uid, 'clasificar_tickets') THEN
            RAISE EXCEPTION 'El usuario no tiene permiso para clasificar tickets';
        END IF;
    END IF;

    -- Asignacion / reasignacion.
    IF NEW.id_responsable IS DISTINCT FROM OLD.id_responsable THEN
        IF NOT fn_usuario_tiene_permiso(v_uid, 'asignar_tickets') THEN
            RAISE EXCEPTION 'El usuario no tiene permiso para asignar o reasignar responsables';
        END IF;
    END IF;

    -- Cambio de estado: quien lo hace.
    IF NEW.estado IS DISTINCT FROM OLD.estado THEN

        IF OLD.estado = 'Registrado' AND NEW.estado = 'Asignado' THEN
            IF NOT fn_usuario_tiene_permiso(v_uid, 'asignar_tickets') THEN
                RAISE EXCEPTION 'El usuario no tiene permiso para asignar tickets';
            END IF;

        ELSIF NEW.estado = 'Cerrado' THEN
            IF NOT fn_usuario_tiene_permiso(v_uid, 'confirmar_cierre_tickets') THEN
                RAISE EXCEPTION 'El usuario no tiene permiso para confirmar el cierre';
            END IF;

            IF NOT v_admin
               AND v_uid NOT IN (NEW.id_solicitante, NEW.creado_por) THEN
                RAISE EXCEPTION
                'Solo el solicitante, quien creó el ticket o un administrador puede confirmar el cierre';
            END IF;

        ELSE
            IF NOT v_admin THEN
                IF v_uid IS DISTINCT FROM NEW.id_responsable THEN
                    RAISE EXCEPTION
                    'Solo el responsable asignado o un administrador puede cambiar el estado del ticket';
                END IF;

                IF NOT fn_usuario_tiene_permiso(v_uid, 'cambiar_estado_tickets') THEN
                    RAISE EXCEPTION 'El usuario no tiene permiso para cambiar el estado de tickets';
                END IF;
            END IF;
        END IF;

        IF NEW.estado = 'Resuelto'
           AND NOT EXISTS (
               SELECT 1 FROM ticket_resoluciones r WHERE r.id_ticket = NEW.id_ticket
           ) THEN
            RAISE EXCEPTION
            'Debe registrar la resolución (con o sin solución) antes de marcar el ticket como Resuelto';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_ticket_s4_actualizacion ON tickets;
CREATE TRIGGER trg_validar_ticket_s4_actualizacion
BEFORE UPDATE ON tickets
FOR EACH ROW
EXECUTE FUNCTION fn_s4_validar_ticket_update();

-- Periodos fuera de servicio: no se abren sobre tickets en estado final.
CREATE OR REPLACE FUNCTION fn_s4_validar_periodo_fuera_servicio()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_estado VARCHAR(30);
BEGIN
    SELECT estado INTO v_estado FROM tickets WHERE id_ticket = NEW.id_ticket;

    IF v_estado IN ('Resuelto', 'Cerrado', 'Cancelado', 'Duplicado') THEN
        RAISE EXCEPTION
        'No se puede abrir un periodo fuera de servicio en un ticket %', v_estado;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_fuera_servicio_estado ON ticket_periodos_fuera_servicio;
CREATE TRIGGER trg_validar_fuera_servicio_estado
BEFORE INSERT ON ticket_periodos_fuera_servicio
FOR EACH ROW
EXECUTE FUNCTION fn_s4_validar_periodo_fuera_servicio();


-- ============================================================
-- 4. AUDITORIA, ACCESOS Y EXPORTACIONES (append-only)
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_log (
    id_auditoria BIGSERIAL PRIMARY KEY,
    fecha TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tabla VARCHAR(63) NOT NULL,
    operacion VARCHAR(10) NOT NULL,
    pk TEXT NOT NULL,
    id_usuario_app INTEGER,
    usuario_bd TEXT NOT NULL DEFAULT session_user,
    campos_modificados TEXT[],
    datos_anteriores JSONB,
    datos_nuevos JSONB,

    CONSTRAINT chk_audit_operacion
        CHECK (operacion IN ('INSERT', 'UPDATE', 'DELETE'))
);

CREATE INDEX IF NOT EXISTS idx_audit_tabla_pk ON audit_log(tabla, pk);
CREATE INDEX IF NOT EXISTS idx_audit_fecha ON audit_log(fecha);
CREATE INDEX IF NOT EXISTS idx_audit_usuario ON audit_log(id_usuario_app);

CREATE TABLE IF NOT EXISTS registro_accesos (
    id_acceso BIGSERIAL PRIMARY KEY,
    fecha TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    correo VARCHAR(150) NOT NULL,
    exito BOOLEAN NOT NULL,
    ip INET,
    detalle VARCHAR(200)
);

CREATE INDEX IF NOT EXISTS idx_accesos_correo_fecha ON registro_accesos(correo, fecha);

CREATE TABLE IF NOT EXISTS registro_exportaciones (
    id_exportacion BIGSERIAL PRIMARY KEY,
    id_usuario INTEGER NOT NULL,
    fecha TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    formato VARCHAR(10) NOT NULL DEFAULT 'CSV',
    filtros JSONB NOT NULL DEFAULT '{}'::JSONB,
    filas INTEGER NOT NULL DEFAULT 0,

    CONSTRAINT fk_exportacion_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
);

CREATE INDEX IF NOT EXISTS idx_exportaciones_usuario ON registro_exportaciones(id_usuario, fecha);

-- Trigger generico de auditoria. TG_ARGV[0] = columnas de la llave primaria.
-- Nunca guarda contrasena_hash: solo deja constancia de que cambio.
CREATE OR REPLACE FUNCTION fn_auditar_cambio()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_old JSONB;
    v_new JSONB;
    v_pk TEXT;
    v_cols TEXT[];
    v_hash_cambio BOOLEAN := FALSE;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        v_old := to_jsonb(OLD);
    END IF;
    IF TG_OP <> 'DELETE' THEN
        v_new := to_jsonb(NEW);
    END IF;

    IF TG_OP = 'UPDATE' THEN
        v_hash_cambio := (v_new -> 'contrasena_hash') IS DISTINCT FROM (v_old -> 'contrasena_hash');
    END IF;

    v_old := v_old - 'contrasena_hash';
    v_new := v_new - 'contrasena_hash';

    SELECT string_agg(COALESCE(COALESCE(v_new, v_old) ->> c, ''), '-' ORDER BY ord)
    INTO v_pk
    FROM unnest(string_to_array(TG_ARGV[0], ',')) WITH ORDINALITY AS u(c, ord);

    IF TG_OP = 'UPDATE' THEN
        SELECT array_agg(k ORDER BY k)
        INTO v_cols
        FROM jsonb_object_keys(v_new) AS k
        WHERE (v_new -> k) IS DISTINCT FROM (v_old -> k);

        IF v_hash_cambio THEN
            v_cols := array_append(COALESCE(v_cols, ARRAY[]::TEXT[]), 'contrasena_hash');
        END IF;

        IF v_cols IS NULL THEN
            RETURN NULL;
        END IF;
    END IF;

    INSERT INTO audit_log (tabla, operacion, pk, id_usuario_app,
                           campos_modificados, datos_anteriores, datos_nuevos)
    VALUES (TG_TABLE_NAME, TG_OP, v_pk, fn_usuario_actual(),
            v_cols, v_old, v_new);

    RETURN NULL;
END;
$$;

DO $$
DECLARE
    r RECORD;
BEGIN
    FOR r IN
        SELECT * FROM (VALUES
            ('usuarios',             'id_usuario'),
            ('roles',                'id_rol'),
            ('permisos',             'id_permiso'),
            ('rol_permisos',         'id_rol,id_permiso'),
            ('areas',                'id_area'),
            ('categorias_equipo',    'id_categoria'),
            ('equipos',              'id_equipo'),
            ('tipos_solicitud',      'id_tipo'),
            ('prioridades',          'id_prioridad'),
            ('tickets',              'id_ticket'),
            ('ticket_participantes', 'id_ticket,id_usuario'),
            ('ticket_evidencias',    'id_evidencia'),
            ('ticket_resoluciones',  'id_resolucion'),
            ('app_configuracion',    'clave')
        ) AS x(tabla, pk)
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_auditoria ON %I', r.tabla);
        EXECUTE format(
            'CREATE TRIGGER trg_auditoria AFTER INSERT OR UPDATE OR DELETE ON %I '
            'FOR EACH ROW EXECUTE FUNCTION fn_auditar_cambio(%L)',
            r.tabla, r.pk);
    END LOOP;
END $$;

-- Intentos de acceso y bloqueo temporal (la aplicacion los invoca en el login).
CREATE OR REPLACE FUNCTION fn_registrar_acceso(
    p_correo TEXT,
    p_exito BOOLEAN,
    p_ip INET DEFAULT NULL,
    p_detalle TEXT DEFAULT NULL
)
RETURNS VOID
LANGUAGE sql VOLATILE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    INSERT INTO registro_accesos (correo, exito, ip, detalle)
    VALUES (LOWER(LEFT(TRIM(p_correo), 150)), p_exito, p_ip, LEFT(p_detalle, 200));
$$;

-- Devuelve hasta cuando esta bloqueado el correo (NULL si no lo esta).
CREATE OR REPLACE FUNCTION fn_cuenta_bloqueada(p_correo TEXT)
RETURNS TIMESTAMP
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_max INTEGER := fn_config_valor('acceso.max_intentos_fallidos', '5')::INTEGER;
    v_min INTEGER := fn_config_valor('acceso.minutos_bloqueo', '15')::INTEGER;
    v_correo TEXT := LOWER(LEFT(TRIM(p_correo), 150));
    v_ultimo_ok TIMESTAMP;
    v_fallos INTEGER;
    v_ultimo_fallo TIMESTAMP;
BEGIN
    SELECT MAX(fecha) INTO v_ultimo_ok
    FROM registro_accesos WHERE correo = v_correo AND exito;

    SELECT COUNT(*), MAX(fecha)
    INTO v_fallos, v_ultimo_fallo
    FROM registro_accesos
    WHERE correo = v_correo
      AND NOT exito
      AND fecha > COALESCE(v_ultimo_ok, '-infinity'::TIMESTAMP)
      AND fecha > CURRENT_TIMESTAMP - make_interval(mins => v_min);

    IF v_fallos >= v_max THEN
        RETURN v_ultimo_fallo + make_interval(mins => v_min);
    END IF;

    RETURN NULL;
END;
$$;


-- ============================================================
-- 5. PROTECCION DE HISTORIALES Y REGISTROS (HU-11)
-- ============================================================

-- Bloqueo de TRUNCATE (la funcion del Sprint 3 solo cubre UPDATE/DELETE por fila).
CREATE OR REPLACE FUNCTION fn_bloquear_truncate()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'No se permite vaciar la tabla %', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fn_bloquear_borrado()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION
    'Los registros de % no se eliminan; use el estado (desactivar) para conservar la trazabilidad',
    TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

-- Evidencias: no se editan ni se borran; solo se puede vincular una vez
-- a su comentario o a la resolucion.
CREATE OR REPLACE FUNCTION fn_proteger_evidencia()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Las evidencias no pueden eliminarse';
    END IF;

    IF (to_jsonb(NEW) - 'id_comentario' - 'id_resolucion')
       IS DISTINCT FROM (to_jsonb(OLD) - 'id_comentario' - 'id_resolucion') THEN
        RAISE EXCEPTION 'Las evidencias no pueden modificarse';
    END IF;

    IF (OLD.id_comentario IS NOT NULL
        AND NEW.id_comentario IS DISTINCT FROM OLD.id_comentario)
       OR (OLD.id_resolucion IS NOT NULL
        AND NEW.id_resolucion IS DISTINCT FROM OLD.id_resolucion) THEN
        RAISE EXCEPTION 'La vinculación de la evidencia no puede cambiarse';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql
SET search_path = public, pg_temp;

-- Comentarios: el Sprint 3 protegia ticket, autor y fecha; ahora tambien el texto
-- (la documentacion indica que los comentarios no se editan ni se borran).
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

    IF NEW.comentario IS DISTINCT FROM OLD.comentario THEN
        RAISE EXCEPTION
        'Los comentarios no pueden editarse';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql
SET search_path = public, pg_temp;

DO $$
DECLARE
    t TEXT;
BEGIN
    -- Historiales y registros: ni UPDATE/DELETE ni TRUNCATE.
    FOREACH t IN ARRAY ARRAY['ticket_resoluciones', 'audit_log',
                             'registro_accesos', 'registro_exportaciones']
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_proteger_registro ON %I', t);
        EXECUTE format(
            'CREATE TRIGGER trg_proteger_registro BEFORE UPDATE OR DELETE ON %I '
            'FOR EACH ROW EXECUTE FUNCTION fn_bloquear_modificacion_historial()', t);
        EXECUTE format('ALTER TABLE %I ENABLE ALWAYS TRIGGER trg_proteger_registro', t);
    END LOOP;

    -- Sin TRUNCATE en historiales, evidencias, comentarios y entidades principales.
    FOREACH t IN ARRAY ARRAY['ticket_resoluciones', 'audit_log', 'registro_accesos',
                             'registro_exportaciones', 'ticket_asignaciones',
                             'ticket_historial_estados', 'ticket_comentarios',
                             'ticket_evidencias', 'ticket_periodos_fuera_servicio',
                             'tickets', 'usuarios', 'equipos',
                             'ticket_participantes']
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_bloquear_truncate ON %I', t);
        EXECUTE format(
            'CREATE TRIGGER trg_bloquear_truncate BEFORE TRUNCATE ON %I '
            'FOR EACH STATEMENT EXECUTE FUNCTION fn_bloquear_truncate()', t);
        EXECUTE format('ALTER TABLE %I ENABLE ALWAYS TRIGGER trg_bloquear_truncate', t);
    END LOOP;

    -- Los historiales del Sprint 3 tambien se protegen aunque se desactiven triggers de usuario.
    FOREACH t IN ARRAY ARRAY['ticket_asignaciones', 'ticket_historial_estados']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ALWAYS TRIGGER %I', t,
                       CASE t WHEN 'ticket_asignaciones' THEN 'trg_proteger_asignaciones'
                              ELSE 'trg_proteger_historial_estados' END);
    END LOOP;
    ALTER TABLE ticket_comentarios ENABLE ALWAYS TRIGGER trg_proteger_comentario;

    -- Entidades que se desactivan, no se borran.
    FOREACH t IN ARRAY ARRAY['tickets', 'usuarios', 'equipos']
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_bloquear_borrado ON %I', t);
        EXECUTE format(
            'CREATE TRIGGER trg_bloquear_borrado BEFORE DELETE ON %I '
            'FOR EACH ROW EXECUTE FUNCTION fn_bloquear_borrado()', t);
        EXECUTE format('ALTER TABLE %I ENABLE ALWAYS TRIGGER trg_bloquear_borrado', t);
    END LOOP;
END $$;

DROP TRIGGER IF EXISTS trg_proteger_evidencia ON ticket_evidencias;
CREATE TRIGGER trg_proteger_evidencia
BEFORE UPDATE OR DELETE ON ticket_evidencias
FOR EACH ROW
EXECUTE FUNCTION fn_proteger_evidencia();
ALTER TABLE ticket_evidencias ENABLE ALWAYS TRIGGER trg_proteger_evidencia;


-- ============================================================
-- 6. REGLAS DE INTEGRIDAD ADICIONALES (usuarios, catalogos, evidencias)
-- ============================================================

-- Siempre debe existir al menos un administrador activo.
CREATE OR REPLACE FUNCTION fn_proteger_ultimo_admin()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rol_old TEXT;
    v_rol_new TEXT;
BEGIN
    SELECT nombre INTO v_rol_old FROM roles WHERE id_rol = OLD.id_rol;
    SELECT nombre INTO v_rol_new FROM roles WHERE id_rol = NEW.id_rol;

    IF OLD.estado = TRUE AND v_rol_old = 'Administrador'
       AND (NEW.estado = FALSE OR v_rol_new IS DISTINCT FROM 'Administrador') THEN

        IF NOT EXISTS (
            SELECT 1
            FROM usuarios u
            JOIN roles r ON r.id_rol = u.id_rol
            WHERE u.estado = TRUE
              AND r.nombre = 'Administrador'
              AND u.id_usuario <> OLD.id_usuario
        ) THEN
            RAISE EXCEPTION
            'Debe existir al menos un administrador activo en el sistema';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_proteger_ultimo_admin ON usuarios;
CREATE TRIGGER trg_proteger_ultimo_admin
BEFORE UPDATE OF estado, id_rol ON usuarios
FOR EACH ROW
EXECUTE FUNCTION fn_proteger_ultimo_admin();

-- Un area o categoria no se desactiva si tiene equipos activos (regla de HU-04).
CREATE OR REPLACE FUNCTION fn_validar_desactivar_catalogo()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF OLD.estado = TRUE AND NEW.estado = FALSE THEN
        IF TG_TABLE_NAME = 'areas'
           AND EXISTS (SELECT 1 FROM equipos WHERE id_area = OLD.id_area AND estado = TRUE) THEN
            RAISE EXCEPTION 'No se puede desactivar el área: tiene equipos activos';
        END IF;

        IF TG_TABLE_NAME = 'categorias_equipo'
           AND EXISTS (SELECT 1 FROM equipos WHERE id_categoria = OLD.id_categoria AND estado = TRUE) THEN
            RAISE EXCEPTION 'No se puede desactivar la categoría: tiene equipos activos';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validar_desactivar_area ON areas;
CREATE TRIGGER trg_validar_desactivar_area
BEFORE UPDATE OF estado ON areas
FOR EACH ROW
EXECUTE FUNCTION fn_validar_desactivar_catalogo();

DROP TRIGGER IF EXISTS trg_validar_desactivar_categoria ON categorias_equipo;
CREATE TRIGGER trg_validar_desactivar_categoria
BEFORE UPDATE OF estado ON categorias_equipo
FOR EACH ROW
EXECUTE FUNCTION fn_validar_desactivar_catalogo();

-- Restricciones nuevas: se aplican a todo dato NUEVO; los datos existentes
-- se validan despues y, si alguno no cumple, solo se avisa (no se pierde nada).
DO $$
DECLARE
    r RECORD;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_usuario_correo_formato') THEN
        ALTER TABLE usuarios ADD CONSTRAINT chk_usuario_correo_formato
        CHECK (correo ~* '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$') NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_usuario_hash_no_vacio') THEN
        ALTER TABLE usuarios ADD CONSTRAINT chk_usuario_hash_no_vacio
        CHECK (LENGTH(TRIM(contrasena_hash)) >= 20) NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_ticket_estado_valido') THEN
        ALTER TABLE tickets ADD CONSTRAINT chk_ticket_estado_valido
        CHECK (estado IN ('Registrado', 'Asignado', 'En_atencion', 'En_espera',
                          'Resuelto', 'Cerrado', 'Cancelado', 'Duplicado')) NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_ticket_titulo_no_vacio') THEN
        ALTER TABLE tickets ADD CONSTRAINT chk_ticket_titulo_no_vacio
        CHECK (LENGTH(TRIM(titulo)) > 0) NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_evidencia_tipo_mime') THEN
        ALTER TABLE ticket_evidencias ADD CONSTRAINT chk_evidencia_tipo_mime
        CHECK (tipo_mime IN ('image/jpeg', 'image/jpg', 'image/png', 'application/pdf')) NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_evidencia_ruta_segura') THEN
        ALTER TABLE ticket_evidencias ADD CONSTRAINT chk_evidencia_ruta_segura
        CHECK (ruta_archivo !~ '(^|[\\/])\.\.([\\/]|$)') NOT VALID;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_evidencia_nombre_seguro') THEN
        ALTER TABLE ticket_evidencias ADD CONSTRAINT chk_evidencia_nombre_seguro
        CHECK (nombre_archivo !~ '[\\/]' AND nombre_archivo !~ '\.\.') NOT VALID;
    END IF;

    FOR r IN
        SELECT * FROM (VALUES
            ('usuarios',          'chk_usuario_correo_formato'),
            ('usuarios',          'chk_usuario_hash_no_vacio'),
            ('tickets',           'chk_ticket_estado_valido'),
            ('tickets',           'chk_ticket_titulo_no_vacio'),
            ('ticket_evidencias', 'chk_evidencia_tipo_mime'),
            ('ticket_evidencias', 'chk_evidencia_ruta_segura'),
            ('ticket_evidencias', 'chk_evidencia_nombre_seguro')
        ) AS x(tabla, restriccion)
    LOOP
        BEGIN
            EXECUTE format('ALTER TABLE %I VALIDATE CONSTRAINT %I', r.tabla, r.restriccion);
        EXCEPTION WHEN check_violation THEN
            RAISE NOTICE 'Hay datos anteriores que no cumplen % en %; la restriccion rige para datos nuevos',
                         r.restriccion, r.tabla;
        END;
    END LOOP;
END $$;


-- ============================================================
-- 7. FUNCIONES DE SPRINT 3 EJECUTADAS CON PRIVILEGIOS FIJOS
-- ============================================================
-- Sin cambiar su logica: se ejecutan con los privilegios del propietario y
-- search_path fijo. Asi escriben el historial aunque quien opera no pueda
-- insertar directamente en esas tablas, y sus validaciones no se ven
-- afectadas por la seguridad por filas.

ALTER FUNCTION fn_registrar_asignacion()          SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION fn_historial_estado_ticket()       SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION fn_validar_estado_ticket()         SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION fn_validar_participante_ticket()   SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION fn_validar_evidencia_comentario()  SECURITY DEFINER SET search_path = public, pg_temp;


-- ============================================================
-- 8. HU-11: HISTORIAL CRONOLOGICO DEL TICKET
-- ============================================================

-- Seguridad de las vistas del Sprint 3: ahora respetan los permisos de quien consulta.
ALTER VIEW vw_ticket_seguimiento SET (security_invoker = true);
ALTER VIEW vw_tiempos_ticket     SET (security_invoker = true);

-- Fechas clave del ciclo de vida del ticket.
CREATE OR REPLACE VIEW vw_ticket_ciclo
WITH (security_invoker = true) AS
SELECT
    t.id_ticket,
    t.folio,
    t.estado,
    t.reincidencia_de_ticket_id,
    r.tipo_resolucion,
    r.costo_total,
    (SELECT MAX(h.fecha_cambio)
       FROM ticket_historial_estados h
      WHERE h.id_ticket = t.id_ticket AND h.estado_nuevo = 'Resuelto') AS fecha_resolucion,
    (SELECT MAX(h.fecha_cambio)
       FROM ticket_historial_estados h
      WHERE h.id_ticket = t.id_ticket AND h.estado_nuevo = 'Cerrado') AS fecha_cierre,
    (SELECT h.id_usuario
       FROM ticket_historial_estados h
      WHERE h.id_ticket = t.id_ticket AND h.estado_nuevo = 'Cerrado'
      ORDER BY h.fecha_cambio DESC, h.id_historial DESC
      LIMIT 1) AS id_cerrado_por
FROM tickets t
LEFT JOIN ticket_resoluciones r ON r.id_ticket = t.id_ticket;

-- Linea de tiempo completa: que paso, cuando y quien lo hizo.
-- Reemplaza en la practica a vw_ticket_seguimiento (que se conserva sin cambios de columnas).
CREATE OR REPLACE VIEW vw_ticket_historial
WITH (security_invoker = true) AS
SELECT
    ev.id_ticket,
    t.folio,
    ev.fecha,
    ev.tipo_evento,
    ev.accion,
    ev.detalle,
    ev.id_usuario,
    (u.nombre || ' ' || u.apellido)::TEXT AS usuario,
    ro.nombre::TEXT AS rol_usuario,
    ev.orden
FROM (
    -- Registro inicial y cambios de estado
    SELECT h.id_ticket, h.fecha_cambio AS fecha,
           (CASE WHEN h.estado_anterior IS NULL THEN 'Registro' ELSE 'Estado' END)::TEXT AS tipo_evento,
           (CASE WHEN h.estado_anterior IS NULL THEN 'Ticket registrado'
                 ELSE 'Cambio de estado: ' || h.estado_anterior || ' -> ' || h.estado_nuevo
            END)::TEXT AS accion,
           h.motivo::TEXT AS detalle,
           h.id_usuario, h.id_historial AS orden
    FROM ticket_historial_estados h

    UNION ALL
    -- Asignaciones y reasignaciones
    SELECT a.id_ticket, a.fecha_asignacion,
           'Asignación'::TEXT,
           (CASE WHEN a.id_responsable_anterior IS NULL THEN 'Asignación de responsable'
                 ELSE 'Reasignación de responsable' END)::TEXT,
           ('De: ' || COALESCE((SELECT x.nombre || ' ' || x.apellido FROM usuarios x
                                 WHERE x.id_usuario = a.id_responsable_anterior), '-')
            || ' | A: ' || COALESCE((SELECT x.nombre || ' ' || x.apellido FROM usuarios x
                                      WHERE x.id_usuario = a.id_responsable_nuevo), '-')
            || ' | Motivo: ' || a.motivo)::TEXT,
           a.id_usuario_asignador, a.id_asignacion
    FROM ticket_asignaciones a

    UNION ALL
    -- Comentarios
    SELECT c.id_ticket, c.fecha_creacion, 'Comentario'::TEXT, 'Comentario registrado'::TEXT,
           c.comentario::TEXT, c.id_usuario, c.id_comentario
    FROM ticket_comentarios c

    UNION ALL
    -- Evidencias
    SELECT e.id_ticket, e.fecha_subida, 'Evidencia'::TEXT, 'Evidencia adjuntada'::TEXT,
           e.nombre_archivo::TEXT, e.id_usuario, e.id_evidencia::BIGINT
    FROM ticket_evidencias e

    UNION ALL
    -- Periodos fuera de servicio (inicio)
    SELECT p.id_ticket, p.fecha_inicio, 'Fuera de servicio'::TEXT,
           'Inicio de periodo fuera de servicio'::TEXT,
           p.motivo::TEXT, p.id_usuario, p.id_periodo
    FROM ticket_periodos_fuera_servicio p

    UNION ALL
    -- Periodos fuera de servicio (fin, lo cierra el sistema)
    SELECT p.id_ticket, p.fecha_fin, 'Fuera de servicio'::TEXT,
           'Fin de periodo fuera de servicio'::TEXT,
           NULL::TEXT, NULL::INTEGER, p.id_periodo
    FROM ticket_periodos_fuera_servicio p
    WHERE p.fecha_fin IS NOT NULL

    UNION ALL
    -- Resolucion (con o sin solucion)
    SELECT r.id_ticket, r.fecha_resolucion, 'Resolución'::TEXT,
           (CASE r.tipo_resolucion WHEN 'Con_solucion' THEN 'Resolución con solución'
                                   ELSE 'Resolución sin solución' END)::TEXT,
           (CASE r.tipo_resolucion
                 WHEN 'Con_solucion' THEN 'Diagnóstico: ' || r.diagnostico
                      || ' | Solución: ' || r.solucion
                 ELSE 'Diagnóstico: ' || r.diagnostico
                      || ' | Justificación: ' || r.justificacion
                      || ' | Acciones intentadas: ' || r.acciones_intentadas
            END || ' | Costo total: ' || r.costo_total::TEXT)::TEXT,
           r.id_usuario, r.id_resolucion
    FROM ticket_resoluciones r

    UNION ALL
    -- Nueva atencion relacionada (en el ticket NUEVO)
    SELECT n.id_ticket, n.fecha_creacion, 'Reincidencia'::TEXT,
           'Nueva atención relacionada con el ticket anterior'::TEXT,
           ('Ticket anterior: ' || o.folio)::TEXT, n.creado_por, n.id_ticket::BIGINT
    FROM tickets n
    JOIN tickets o ON o.id_ticket = n.reincidencia_de_ticket_id

    UNION ALL
    -- Nueva atencion relacionada (en el ticket ANTERIOR)
    SELECT n.reincidencia_de_ticket_id, n.fecha_creacion, 'Reincidencia'::TEXT,
           'El problema reapareció: se creó una nueva atención'::TEXT,
           ('Nueva atención: ' || n.folio)::TEXT, n.creado_por, n.id_ticket::BIGINT
    FROM tickets n
    WHERE n.reincidencia_de_ticket_id IS NOT NULL

    UNION ALL
    -- Cambios de clasificacion (desde la bitacora de auditoria)
    SELECT a.pk::INTEGER, a.fecha, 'Clasificación'::TEXT, 'Cambio de clasificación'::TEXT,
           ('Tipo: ' || COALESCE(a.datos_anteriores ->> 'id_tipo', '-') || ' -> ' || COALESCE(a.datos_nuevos ->> 'id_tipo', '-')
            || ' | Prioridad: ' || COALESCE(a.datos_anteriores ->> 'id_prioridad', '-') || ' -> ' || COALESCE(a.datos_nuevos ->> 'id_prioridad', '-')
            || ' | Categoría: ' || COALESCE(a.datos_anteriores ->> 'categoria', '-') || ' -> ' || COALESCE(a.datos_nuevos ->> 'categoria', '-'))::TEXT,
           a.id_usuario_app, a.id_auditoria
    FROM audit_log a
    WHERE a.tabla = 'tickets'
      AND a.operacion = 'UPDATE'
      AND a.campos_modificados && ARRAY['id_tipo', 'id_prioridad', 'categoria']::TEXT[]
) ev
JOIN tickets t ON t.id_ticket = ev.id_ticket
LEFT JOIN usuarios u ON u.id_usuario = ev.id_usuario
LEFT JOIN roles ro ON ro.id_rol = u.id_rol;

-- Consulta del historial con comprobacion de permiso y de pertenencia al ticket.
CREATE OR REPLACE FUNCTION fn_historial_ticket(p_id_ticket INTEGER)
RETURNS SETOF vw_ticket_historial
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER := fn_usuario_actual();
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Se requiere un usuario autenticado' USING ERRCODE = '28000';
    END IF;

    IF NOT fn_usuario_tiene_permiso(v_uid, 'consultar_historial_tickets') THEN
        RAISE EXCEPTION 'El usuario no tiene permiso para consultar el historial'
        USING ERRCODE = '42501';
    END IF;

    IF NOT fn_puede_ver_ticket(p_id_ticket, v_uid) THEN
        RAISE EXCEPTION 'El usuario no está autorizado para consultar este ticket'
        USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    SELECT h.*
    FROM vw_ticket_historial h
    WHERE h.id_ticket = p_id_ticket
    ORDER BY h.fecha,
             CASE h.tipo_evento WHEN 'Registro' THEN 0 WHEN 'Reincidencia' THEN 1 ELSE 2 END,
             h.orden;
END;
$$;


-- ============================================================
-- 9. HU-12: PANEL, MANTENIMIENTOS PREVENTIVOS Y EXPORTACION
-- ============================================================

-- Una fila por ticket con los datos necesarios para resumir y exportar.
CREATE OR REPLACE VIEW vw_panel_tickets
WITH (security_invoker = true) AS
SELECT
    t.id_ticket,
    t.folio,
    t.titulo,
    t.estado,
    t.fecha_creacion,
    t.fecha_actualizacion,
    t.id_equipo,
    e.codigo AS equipo_codigo,
    e.nombre AS equipo_nombre,
    e.id_area,
    a.nombre AS area,
    t.id_prioridad,
    p.nombre AS prioridad,
    p.nivel AS prioridad_nivel,
    t.id_tipo,
    ts.nombre AS tipo,
    t.categoria,
    t.id_solicitante,
    (su.nombre || ' ' || su.apellido) AS solicitante,
    t.id_responsable,
    (ru.nombre || ' ' || ru.apellido) AS responsable,
    t.reincidencia_de_ticket_id,
    ot.folio AS reincidencia_de_folio,
    (t.estado NOT IN ('Resuelto', 'Cerrado', 'Cancelado', 'Duplicado')) AS abierto
FROM tickets t
LEFT JOIN equipos e ON e.id_equipo = t.id_equipo
LEFT JOIN areas a ON a.id_area = e.id_area
LEFT JOIN prioridades p ON p.id_prioridad = t.id_prioridad
LEFT JOIN tipos_solicitud ts ON ts.id_tipo = t.id_tipo
LEFT JOIN usuarios su ON su.id_usuario = t.id_solicitante
LEFT JOIN usuarios ru ON ru.id_usuario = t.id_responsable
LEFT JOIN tickets ot ON ot.id_ticket = t.reincidencia_de_ticket_id;

-- UNICA fuente de filtros del panel y de la exportacion: por eso los conteos
-- del resumen siempre coinciden con las filas exportadas. Funcion interna.
CREATE OR REPLACE FUNCTION fn_panel_base(
    p_uid INTEGER,
    p_desde DATE DEFAULT NULL,
    p_hasta DATE DEFAULT NULL,
    p_id_area INTEGER DEFAULT NULL,
    p_id_equipo INTEGER DEFAULT NULL,
    p_id_prioridad INTEGER DEFAULT NULL,
    p_id_responsable INTEGER DEFAULT NULL,
    p_id_tipo INTEGER DEFAULT NULL,
    p_estado TEXT DEFAULT NULL
)
RETURNS SETOF vw_panel_tickets
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT v.*
    FROM vw_panel_tickets v
    WHERE fn_puede_ver_ticket(v.id_ticket, p_uid)
      AND (p_desde IS NULL OR v.fecha_creacion >= p_desde)
      AND (p_hasta IS NULL OR v.fecha_creacion < (p_hasta + 1))
      AND (p_id_area IS NULL OR v.id_area = p_id_area)
      AND (p_id_equipo IS NULL OR v.id_equipo = p_id_equipo)
      AND (p_id_prioridad IS NULL OR v.id_prioridad = p_id_prioridad)
      AND (p_id_responsable IS NULL OR v.id_responsable = p_id_responsable)
      AND (p_id_tipo IS NULL OR v.id_tipo = p_id_tipo)
      AND (p_estado IS NULL OR v.estado = p_estado);
$$;

-- Resumen del panel (dimension / categoria / total) segun permisos y filtros.
CREATE OR REPLACE FUNCTION fn_panel_resumen(
    p_desde DATE DEFAULT NULL,
    p_hasta DATE DEFAULT NULL,
    p_id_area INTEGER DEFAULT NULL,
    p_id_equipo INTEGER DEFAULT NULL,
    p_id_prioridad INTEGER DEFAULT NULL,
    p_id_responsable INTEGER DEFAULT NULL,
    p_id_tipo INTEGER DEFAULT NULL,
    p_estado TEXT DEFAULT NULL
)
RETURNS TABLE (dimension TEXT, categoria TEXT, total BIGINT)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER := fn_usuario_actual();
    v_dias INTEGER := fn_config_valor('panel.dias_sin_actualizar', '7')::INTEGER;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Se requiere un usuario autenticado' USING ERRCODE = '28000';
    END IF;

    IF NOT fn_usuario_tiene_permiso(v_uid, 'ver_panel') THEN
        RAISE EXCEPTION 'El usuario no tiene permiso para consultar el panel'
        USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    WITH b AS (
        SELECT * FROM fn_panel_base(v_uid, p_desde, p_hasta, p_id_area, p_id_equipo,
                                    p_id_prioridad, p_id_responsable, p_id_tipo, p_estado)
    ),
    r AS (
        SELECT 1 AS ord, 'resumen'::TEXT AS dim, 'Total'::TEXT AS cat, COUNT(*)::BIGINT AS tot FROM b
        UNION ALL SELECT 2, 'resumen', 'Abiertos', COUNT(*) FROM b WHERE b.abierto
        UNION ALL SELECT 3, 'resumen', 'Sin responsable', COUNT(*) FROM b
                   WHERE b.abierto AND b.id_responsable IS NULL
        UNION ALL SELECT 4, 'resumen', 'Críticos abiertos', COUNT(*) FROM b
                   WHERE b.abierto AND b.prioridad_nivel >= 4
        UNION ALL SELECT 5, 'resumen', 'En espera', COUNT(*) FROM b WHERE b.estado = 'En_espera'
        UNION ALL SELECT 6, 'resumen', 'Resueltos por cerrar', COUNT(*) FROM b WHERE b.estado = 'Resuelto'
        UNION ALL SELECT 7, 'resumen', 'Sin actividad reciente', COUNT(*) FROM b
                   WHERE b.abierto
                     AND b.fecha_actualizacion < CURRENT_TIMESTAMP - make_interval(days => v_dias)
        UNION ALL SELECT 8, 'resumen', 'Reincidencias', COUNT(*) FROM b
                   WHERE b.reincidencia_de_ticket_id IS NOT NULL

        UNION ALL SELECT 10, 'estado', b.estado::TEXT, COUNT(*) FROM b GROUP BY b.estado
        UNION ALL SELECT 20, 'prioridad', COALESCE(b.prioridad, 'Sin prioridad')::TEXT, COUNT(*) FROM b
                   GROUP BY COALESCE(b.prioridad, 'Sin prioridad')
        UNION ALL SELECT 30, 'area', COALESCE(b.area, 'Sin área')::TEXT, COUNT(*) FROM b
                   GROUP BY COALESCE(b.area, 'Sin área')
        UNION ALL SELECT 40, 'responsable', COALESCE(b.responsable, 'Sin asignar')::TEXT, COUNT(*) FROM b
                   WHERE b.abierto GROUP BY COALESCE(b.responsable, 'Sin asignar')
        UNION ALL SELECT 50, 'tipo', COALESCE(b.tipo, 'Sin tipo')::TEXT, COUNT(*) FROM b
                   GROUP BY COALESCE(b.tipo, 'Sin tipo')
    )
    SELECT r.dim, r.cat, r.tot FROM r ORDER BY r.ord, r.cat;
END;
$$;

-- Mantenimientos preventivos: proximos y vencidos.
-- Ultima fecha = ultima vez que se resolvio con solucion un ticket de tipo
-- Preventivo del equipo; si nunca ocurrio, la fecha de registro del equipo.
-- Vista interna: se consulta mediante fn_panel_preventivos.
CREATE OR REPLACE VIEW vw_mantenimientos_preventivos AS
WITH base AS (
    SELECT
        e.id_equipo,
        e.codigo,
        e.nombre,
        e.id_area,
        a.nombre AS area,
        e.periodicidad_valor,
        e.periodicidad_unidad,
        COALESCE(
            (SELECT MAX(h.fecha_cambio)
               FROM tickets t
               JOIN ticket_historial_estados h
                 ON h.id_ticket = t.id_ticket AND h.estado_nuevo = 'Resuelto'
               LEFT JOIN tipos_solicitud ts ON ts.id_tipo = t.id_tipo
              WHERE t.id_equipo = e.id_equipo
                AND (ts.nombre = 'Preventivo' OR t.categoria = 'Preventiva')
                AND NOT EXISTS (SELECT 1 FROM ticket_resoluciones r
                                 WHERE r.id_ticket = t.id_ticket
                                   AND r.tipo_resolucion = 'Sin_solucion')),
            e.fecha_registro,
            CURRENT_TIMESTAMP
        ) AS ultima_fecha,
        EXISTS (SELECT 1
                  FROM tickets t
                  LEFT JOIN tipos_solicitud ts ON ts.id_tipo = t.id_tipo
                 WHERE t.id_equipo = e.id_equipo
                   AND (ts.nombre = 'Preventivo' OR t.categoria = 'Preventiva')
                   AND t.estado NOT IN ('Resuelto', 'Cerrado', 'Cancelado', 'Duplicado')
        ) AS tiene_ticket_abierto
    FROM equipos e
    JOIN areas a ON a.id_area = e.id_area
    WHERE e.estado = TRUE
      AND e.requiere_preventivo = TRUE
),
calc AS (
    SELECT b.*,
           b.ultima_fecha + (CASE b.periodicidad_unidad
                                 WHEN 'Dias'    THEN b.periodicidad_valor * INTERVAL '1 day'
                                 WHEN 'Semanas' THEN b.periodicidad_valor * INTERVAL '1 week'
                                 ELSE                b.periodicidad_valor * INTERVAL '1 month'
                             END) AS proxima_fecha
    FROM base b
)
SELECT
    c.id_equipo,
    c.codigo,
    c.nombre,
    c.id_area,
    c.area,
    (c.periodicidad_valor || ' ' || c.periodicidad_unidad) AS periodicidad,
    c.ultima_fecha::DATE AS ultima_fecha,
    c.proxima_fecha::DATE AS proxima_fecha,
    (c.proxima_fecha::DATE - CURRENT_DATE) AS dias_restantes,
    c.tiene_ticket_abierto,
    (CASE
        WHEN c.proxima_fecha < CURRENT_TIMESTAMP THEN 'Vencido'
        WHEN c.proxima_fecha <= CURRENT_TIMESTAMP
             + make_interval(days => fn_config_valor('panel.dias_proximo_preventivo', '7')::INTEGER)
             THEN 'Proximo'
        ELSE 'Vigente'
     END)::TEXT AS situacion
FROM calc c;

CREATE OR REPLACE FUNCTION fn_panel_preventivos(
    p_id_area INTEGER DEFAULT NULL,
    p_situacion TEXT DEFAULT NULL
)
RETURNS SETOF vw_mantenimientos_preventivos
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER := fn_usuario_actual();
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Se requiere un usuario autenticado' USING ERRCODE = '28000';
    END IF;

    IF NOT fn_usuario_tiene_permiso(v_uid, 'ver_panel') THEN
        RAISE EXCEPTION 'El usuario no tiene permiso para consultar el panel'
        USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    SELECT m.*
    FROM vw_mantenimientos_preventivos m
    WHERE (p_id_area IS NULL OR m.id_area = p_id_area)
      AND (p_situacion IS NULL OR m.situacion = p_situacion)
    ORDER BY m.proxima_fecha, m.codigo;
END;
$$;

-- Neutraliza "inyeccion de formulas" al abrir el CSV en hojas de calculo.
CREATE OR REPLACE FUNCTION fn_csv_seguro(p_texto TEXT)
RETURNS TEXT
LANGUAGE sql IMMUTABLE
AS $$
    SELECT CASE WHEN p_texto ~ '^[=+\-@\t\r]' THEN '''' || p_texto ELSE p_texto END;
$$;

-- Exportacion autorizada (misma logica de filtros del panel) y con registro.
CREATE OR REPLACE FUNCTION fn_exportar_tickets(
    p_desde DATE DEFAULT NULL,
    p_hasta DATE DEFAULT NULL,
    p_id_area INTEGER DEFAULT NULL,
    p_id_equipo INTEGER DEFAULT NULL,
    p_id_prioridad INTEGER DEFAULT NULL,
    p_id_responsable INTEGER DEFAULT NULL,
    p_id_tipo INTEGER DEFAULT NULL,
    p_estado TEXT DEFAULT NULL
)
RETURNS TABLE (
    folio TEXT, titulo TEXT, estado TEXT, tipo TEXT, categoria TEXT, prioridad TEXT,
    equipo_codigo TEXT, equipo TEXT, area TEXT, solicitante TEXT, responsable TEXT,
    fecha_creacion TIMESTAMP, fecha_actualizacion TIMESTAMP,
    fecha_resolucion TIMESTAMP, fecha_cierre TIMESTAMP,
    horas_atencion NUMERIC, horas_espera NUMERIC, horas_fuera_servicio NUMERIC,
    tipo_resolucion TEXT, costo_total NUMERIC, reincidencia_de TEXT
)
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_uid INTEGER := fn_usuario_actual();
    v_filas INTEGER;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Se requiere un usuario autenticado' USING ERRCODE = '28000';
    END IF;

    IF NOT fn_usuario_tiene_permiso(v_uid, 'exportar_tickets') THEN
        RAISE EXCEPTION 'El usuario no tiene permiso para exportar tickets'
        USING ERRCODE = '42501';
    END IF;

    RETURN QUERY
    SELECT
        b.folio::TEXT,
        fn_csv_seguro(b.titulo)::TEXT,
        b.estado::TEXT,
        b.tipo::TEXT,
        b.categoria::TEXT,
        b.prioridad::TEXT,
        b.equipo_codigo::TEXT,
        fn_csv_seguro(b.equipo_nombre)::TEXT,
        b.area::TEXT,
        fn_csv_seguro(b.solicitante)::TEXT,
        fn_csv_seguro(b.responsable)::TEXT,
        b.fecha_creacion,
        b.fecha_actualizacion,
        c.fecha_resolucion,
        c.fecha_cierre,
        ROUND(EXTRACT(EPOCH FROM tt.tiempo_atencion) / 3600.0, 2),
        ROUND(EXTRACT(EPOCH FROM tt.tiempo_espera) / 3600.0, 2),
        ROUND(EXTRACT(EPOCH FROM tt.tiempo_fuera_servicio) / 3600.0, 2),
        c.tipo_resolucion::TEXT,
        c.costo_total,
        b.reincidencia_de_folio::TEXT
    FROM fn_panel_base(v_uid, p_desde, p_hasta, p_id_area, p_id_equipo,
                       p_id_prioridad, p_id_responsable, p_id_tipo, p_estado) b
    LEFT JOIN vw_ticket_ciclo c ON c.id_ticket = b.id_ticket
    LEFT JOIN vw_tiempos_ticket tt ON tt.id_ticket = b.id_ticket
    ORDER BY b.fecha_creacion DESC, b.folio;

    GET DIAGNOSTICS v_filas = ROW_COUNT;

    INSERT INTO registro_exportaciones (id_usuario, formato, filtros, filas)
    VALUES (v_uid, 'CSV',
            jsonb_strip_nulls(jsonb_build_object(
                'desde', p_desde, 'hasta', p_hasta, 'id_area', p_id_area,
                'id_equipo', p_id_equipo, 'id_prioridad', p_id_prioridad,
                'id_responsable', p_id_responsable, 'id_tipo', p_id_tipo,
                'estado', p_estado)),
            v_filas);
END;
$$;


-- ============================================================
-- 10. SEGURIDAD POR FILAS (RLS)  -- error 3 de la revision
-- ============================================================
-- "Tickets propios o asignados" ahora tambien lo hace cumplir la BD.
-- ENABLE (no FORCE): el propietario/superusuario las omite; las aplican
-- los roles de aplicacion (ver seccion 13). Sin app.usuario_id => 0 filas.

ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS pol_tickets_select ON tickets;
CREATE POLICY pol_tickets_select ON tickets FOR SELECT
USING (fn_puede_ver_ticket_fila(id_ticket, creado_por, id_solicitante,
                                id_responsable, id_detectado_por));

DROP POLICY IF EXISTS pol_tickets_insert ON tickets;
CREATE POLICY pol_tickets_insert ON tickets FOR INSERT
WITH CHECK (creado_por = fn_usuario_actual()
            AND (
                fn_usuario_tiene_permiso(fn_usuario_actual(), 'crear_tickets')
                OR (
                    reincidencia_de_ticket_id IS NOT NULL
                    AND fn_usuario_tiene_permiso(
                        fn_usuario_actual(), 'crear_atencion_relacionada')
                )
            ));

DROP POLICY IF EXISTS pol_tickets_update ON tickets;
CREATE POLICY pol_tickets_update ON tickets FOR UPDATE
USING (fn_puede_ver_ticket_fila(id_ticket, creado_por, id_solicitante,
                                id_responsable, id_detectado_por))
WITH CHECK (fn_puede_ver_ticket_fila(id_ticket, creado_por, id_solicitante,
                                     id_responsable, id_detectado_por));
-- Sin politica de DELETE: los tickets no se eliminan.

DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['ticket_asignaciones', 'ticket_historial_estados',
                             'ticket_comentarios', 'ticket_evidencias',
                             'ticket_periodos_fuera_servicio', 'ticket_resoluciones',
                             'ticket_participantes']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('DROP POLICY IF EXISTS pol_%s_select ON %I', t, t);
        EXECUTE format(
            'CREATE POLICY pol_%s_select ON %I FOR SELECT USING (fn_puede_ver_ticket(id_ticket))',
            t, t);
    END LOOP;

    -- Escritura: el autor debe ser el usuario del contexto y ver el ticket.
    FOREACH t IN ARRAY ARRAY['ticket_comentarios', 'ticket_evidencias',
                             'ticket_periodos_fuera_servicio', 'ticket_resoluciones']
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS pol_%s_insert ON %I', t, t);
        EXECUTE format(
            'CREATE POLICY pol_%s_insert ON %I FOR INSERT WITH CHECK '
            '(id_usuario = fn_usuario_actual() AND fn_puede_ver_ticket(id_ticket))', t, t);
    END LOOP;
END $$;

DROP POLICY IF EXISTS pol_ticket_participantes_insert ON ticket_participantes;
CREATE POLICY pol_ticket_participantes_insert ON ticket_participantes FOR INSERT
WITH CHECK (fn_puede_ver_ticket(id_ticket));

DROP POLICY IF EXISTS pol_ticket_evidencias_update ON ticket_evidencias;
CREATE POLICY pol_ticket_evidencias_update ON ticket_evidencias FOR UPDATE
USING (id_usuario = fn_usuario_actual() AND fn_puede_ver_ticket(id_ticket))
WITH CHECK (id_usuario = fn_usuario_actual() AND fn_puede_ver_ticket(id_ticket));

DROP POLICY IF EXISTS pol_fuera_servicio_update ON ticket_periodos_fuera_servicio;
CREATE POLICY pol_fuera_servicio_update ON ticket_periodos_fuera_servicio FOR UPDATE
USING (fn_puede_ver_ticket(id_ticket))
WITH CHECK (fn_puede_ver_ticket(id_ticket));

-- Bitacoras: solo quien tenga consultar_auditoria (los historiales de un
-- ticket visibles para sus participantes se leen desde sus propias tablas).
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS pol_audit_select ON audit_log;
CREATE POLICY pol_audit_select ON audit_log FOR SELECT
USING (
    fn_usuario_tiene_permiso(fn_usuario_actual(), 'consultar_auditoria')
    OR CASE WHEN tabla = 'tickets' THEN fn_puede_ver_ticket(pk::INTEGER) ELSE FALSE END
);

ALTER TABLE registro_accesos ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS pol_accesos_select ON registro_accesos;
CREATE POLICY pol_accesos_select ON registro_accesos FOR SELECT
USING (fn_usuario_tiene_permiso(fn_usuario_actual(), 'consultar_auditoria'));

ALTER TABLE registro_exportaciones ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS pol_exportaciones_select ON registro_exportaciones;
CREATE POLICY pol_exportaciones_select ON registro_exportaciones FOR SELECT
USING (id_usuario = fn_usuario_actual()
       OR fn_usuario_tiene_permiso(fn_usuario_actual(), 'consultar_auditoria'));


-- ============================================================
-- 11. INDICES DEL SPRINT 4
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_ticket_fecha_creacion ON tickets(fecha_creacion);
CREATE INDEX IF NOT EXISTS idx_ticket_tipo ON tickets(id_tipo);
CREATE INDEX IF NOT EXISTS idx_participantes_usuario ON ticket_participantes(id_usuario);
CREATE INDEX IF NOT EXISTS idx_historial_ticket_estado ON ticket_historial_estados(id_ticket, estado_nuevo);
CREATE INDEX IF NOT EXISTS idx_equipo_preventivo ON equipos(requiere_preventivo) WHERE estado = TRUE;


-- ============================================================
-- 12. ROL DE APLICACION CON PRIVILEGIOS MINIMOS
-- ============================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rol_app_tickets') THEN
        CREATE ROLE rol_app_tickets NOLOGIN;
    END IF;
END $$;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO rol_app_tickets;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO rol_app_tickets;

-- Lectura de catalogos y configuracion.
GRANT SELECT ON roles, permisos, app_configuracion TO rol_app_tickets;

-- Usuarios, roles y catalogos: se crean/modifican, no se borran.
GRANT SELECT, INSERT, UPDATE ON usuarios, areas, categorias_equipo, equipos,
                                tipos_solicitud, prioridades TO rol_app_tickets;
GRANT SELECT, INSERT, DELETE ON rol_permisos TO rol_app_tickets;

-- Tickets y su seguimiento.
GRANT SELECT, INSERT, UPDATE ON tickets TO rol_app_tickets;
GRANT SELECT, INSERT         ON ticket_participantes, ticket_comentarios,
                                ticket_resoluciones TO rol_app_tickets;
GRANT SELECT, INSERT, UPDATE ON ticket_evidencias, ticket_periodos_fuera_servicio TO rol_app_tickets;

-- Historiales y bitacoras: solo lectura (las escriben los triggers, no la aplicacion).
GRANT SELECT ON ticket_asignaciones, ticket_historial_estados, audit_log,
                registro_accesos, registro_exportaciones,
                registro_versiones_esquema TO rol_app_tickets;

-- Vistas que respetan los permisos de quien consulta.
GRANT SELECT ON vw_ticket_seguimiento, vw_tiempos_ticket, vw_ticket_ciclo,
                vw_ticket_historial, vw_panel_tickets TO rol_app_tickets;

-- Funciones que la aplicacion puede invocar directamente.
GRANT EXECUTE ON FUNCTION
    fn_usuario_actual(),
    fn_usuario_es_admin(INTEGER),
    fn_usuario_tiene_permiso(INTEGER, TEXT),
    fn_puede_ver_ticket(INTEGER, INTEGER),
    fn_puede_ver_ticket_fila(INTEGER, INTEGER, INTEGER, INTEGER, INTEGER, INTEGER),
    fn_historial_ticket(INTEGER),
    fn_panel_resumen(DATE, DATE, INTEGER, INTEGER, INTEGER, INTEGER, INTEGER, TEXT),
    fn_panel_preventivos(INTEGER, TEXT),
    fn_exportar_tickets(DATE, DATE, INTEGER, INTEGER, INTEGER, INTEGER, INTEGER, TEXT),
    fn_registrar_acceso(TEXT, BOOLEAN, INET, TEXT),
    fn_cuenta_bloqueada(TEXT),
    fn_csv_seguro(TEXT)
TO rol_app_tickets;
-- Sin acceso para la aplicacion: fn_panel_base, fn_config_valor, fn_usuario_contexto,
-- vw_mantenimientos_preventivos (solo mediante fn_panel_preventivos).


-- ============================================================
-- 13. COMO CONECTAR FLASK CON EL ROL DE APLICACION  (ejecutar a mano)
-- ============================================================
-- La aplicacion debe usar un rol de login que NO sea propietario de las
-- tablas ni superusuario; de lo contrario PostgreSQL omite las politicas RLS.
--
--   CREATE ROLE app_flask LOGIN PASSWORD '<contrasena-larga-y-unica>' IN ROLE rol_app_tickets;
--   -- y en DATABASE_URL usar app_flask en lugar de postgres.
--
-- Las migraciones y el seed.py deben seguir ejecutandose con el propietario.


-- ============================================================
-- 14. REGISTRO DE LA VERSION
-- ============================================================

INSERT INTO registro_versiones_esquema (version, descripcion)
VALUES ('sprint4',
        'HU-10 resolucion/cierre/reincidencia, HU-11 historial y HU-12 panel; auditoria, RLS y endurecimiento')
ON CONFLICT (version) DO NOTHING;

COMMIT;

-- ============================================================
-- 15. VERIFICACION (solo consulta)
-- ============================================================

SELECT r.nombre AS rol, p.nombre AS permiso
FROM rol_permisos rp
JOIN roles r ON r.id_rol = rp.id_rol
JOIN permisos p ON p.id_permiso = rp.id_permiso
ORDER BY r.id_rol, p.nombre;


-- =====================================================================
-- EXTENSIONES DEL SPRINT 4 (aplicación Flask)
-- Idempotentes. Solo AGREGAN permisos a roles; no cambian tablas ni triggers.
--
-- 1) HU-05: el solicitante elige al responsable al registrar el ticket y la
--    aplicación lo deja en "Asignado" (Registrado -> Asignado). Desde el Sprint 4
--    el trigger fn_s4_validar_ticket_update exige 'asignar_tickets' para esa
--    transición; sin este permiso el registro de tickets fallaría.
--    La aplicación no le ofrece al solicitante ninguna ruta para reasignar.
-- 2) HU-07: el responsable clasifica y reasigna sus tickets (así quedó aceptado
--    en el Sprint 3); el trigger exige 'clasificar_tickets' y 'asignar_tickets'.
-- 3) HU-11: el historial es para cualquier participante autorizado, incluido el
--    solicitante; fn_historial_ticket exige 'consultar_historial_tickets'.
-- =====================================================================

INSERT INTO rol_permisos (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM roles r CROSS JOIN permisos p
WHERE (r.nombre = 'Solicitante'
       AND p.nombre IN ('asignar_tickets', 'consultar_historial_tickets'))
   OR (r.nombre = 'Responsable'
       AND p.nombre IN ('clasificar_tickets', 'asignar_tickets'))
ON CONFLICT DO NOTHING;
