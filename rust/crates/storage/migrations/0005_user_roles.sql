-- Rol de administrador explícito (SEC-04: antes toda cuenta autenticada
-- podía administrar). Los usuarios existentes conservan su capacidad previa.
ALTER TABLE usuarios ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0;
UPDATE usuarios SET is_admin = 1;
