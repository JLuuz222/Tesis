-- =====================================================================
-- Migración 004: umbral de tareas de prioridad alta (paso 2.1, HU20)
--
-- La vista "Carga de trabajo" resalta a quien supere alguno de estos dos
-- umbrales, que se guardan en la tabla parametro para poder cambiarlos sin
-- tocar el código:
--   * umbral_tareas_abiertas (ya existía, valor 10)
--   * umbral_tareas_alta     (nuevo, valor 3)
--
-- Para quién: bases creadas antes del paso 2.1. Solo agrega datos: no
-- cambia la estructura de ninguna tabla.
-- Cómo: ejecutar UNA vez en Workbench, como root, después de la 003.
-- INSERT IGNORE: si el parámetro ya existe, no hace nada (no da error).
-- =====================================================================
SET NAMES utf8mb4;
USE tesis2026;

INSERT IGNORE INTO parametro (clave, valor, descripcion) VALUES
    ('umbral_tareas_alta', '3', 'HU20: tareas abiertas de prioridad alta a partir de las cuales se marca sobrecarga');

-- Para cambiar un umbral más adelante, por ejemplo:
-- UPDATE parametro SET valor = '8' WHERE clave = 'umbral_tareas_abiertas';
