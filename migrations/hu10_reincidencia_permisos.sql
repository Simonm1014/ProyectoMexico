BEGIN;

SET LOCAL search_path TO public, pg_temp;

DO $$
BEGIN
    IF to_regclass('public.tickets') IS NULL
       OR to_regclass('public.ticket_resoluciones') IS NULL
       OR to_regprocedure('public.fn_usuario_actual()') IS NULL
       OR to_regprocedure('public.fn_usuario_contexto(boolean)') IS NULL
       OR to_regprocedure('public.fn_usuario_tiene_permiso(integer,text)') IS NULL
       OR to_regprocedure('public.fn_usuario_es_admin(integer)') IS NULL
       OR to_regprocedure('public.fn_puede_ver_ticket(integer,integer)') IS NULL
       OR NOT EXISTS (
           SELECT 1
           FROM information_schema.columns
           WHERE table_schema = 'public'
             AND table_name = 'tickets'
             AND column_name = 'reincidencia_de_ticket_id'
       )
    THEN
        RAISE EXCEPTION
        'La base no tiene los prerrequisitos de HU-10/Sprint 4. Cargue el esquema Sprint 4 en una base vacía o confirme que se usa el esquema public.';
    END IF;
END;
$$;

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

DROP POLICY IF EXISTS pol_tickets_insert ON tickets;
CREATE POLICY pol_tickets_insert ON tickets FOR INSERT
WITH CHECK (
    creado_por = fn_usuario_actual()
    AND (
        fn_usuario_tiene_permiso(fn_usuario_actual(), 'crear_tickets')
        OR (
            reincidencia_de_ticket_id IS NOT NULL
            AND fn_usuario_tiene_permiso(
                fn_usuario_actual(), 'crear_atencion_relacionada')
        )
    )
);

COMMIT;
