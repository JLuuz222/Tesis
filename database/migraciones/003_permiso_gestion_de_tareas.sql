-- =====================================================================
-- Migración 003: permiso para gestionar las tareas del área (paso 1.1)
--
-- Agrega usuario.gestiona_tareas. Un Administrador o el Jefe del área
-- pueden dárselo a un empleado puntual (por ejemplo, el Director de Rentas
-- dentro de Hacienda). Con el permiso, el empleado gestiona las tareas de
-- su área igual que el jefe: cargarlas, modificarlas, cancelarlas y
-- reasignarlas. NO le permite gestionar usuarios ni dar este permiso.
--
-- Para quién: bases creadas antes del paso 1.1. Una base nueva creada con
-- el der_v3.sql actual ya la tiene.
--
-- Cómo: ejecutar UNA vez en Workbench, conectado como root, DESPUÉS de las
-- migraciones 001 y 002.
-- =====================================================================
SET NAMES utf8mb4;
USE tesis2026;

-- DEFAULT 0: nadie tiene el permiso hasta que un jefe o admin lo otorgue.
ALTER TABLE usuario
    ADD COLUMN gestiona_tareas TINYINT(1) NOT NULL DEFAULT 0 AFTER id_puesto;
