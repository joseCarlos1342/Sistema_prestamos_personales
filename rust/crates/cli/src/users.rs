//! Gestión de usuarios desde la terminal (bootstrap del primer administrador
//! y consulta). Nunca hay credenciales por defecto.

use std::io::Read;
use std::path::Path;

use loan_storage::db::Database;
use loan_storage::user_repo::UserRepository;

use crate::error::CliError;

/// Usuario listado.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UserSummary {
    pub id: i64,
    pub username: String,
    pub is_active: bool,
    pub totp_enabled: bool,
}

/// Crea un usuario validando la contraseña con la misma política que la web
/// (mínimo 8, letras y números) y la hashea con bcrypt.
pub fn create(
    path: &Path,
    username: &str,
    password: &str,
    cost: u32,
    admin: bool,
) -> Result<i64, CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let repo = UserRepository::new(db.connection());
    let username = loan_domain::validators::validate_username(username)
        .map_err(|error| CliError::Config(error.to_string()))?;
    let password = loan_domain::validators::validate_password(password)
        .map_err(|error| CliError::Config(error.to_string()))?;
    if repo.get_by_username(&username)?.is_some() {
        return Err(CliError::Config(format!(
            "el usuario '{username}' ya existe"
        )));
    }
    let hash = bcrypt::hash(password, cost)
        .map_err(|error| CliError::Config(format!("no se pudo hashear: {error}")))?;
    // El primer usuario siempre es administrador (bootstrap sin credenciales
    // por defecto: lo crea un operador con acceso al servidor).
    let is_admin = admin || repo.count()? == 0;
    Ok(repo.create_with_role(&username, &hash, is_admin)?)
}

/// Lee la contraseña desde la entrada estándar (evita que aparezca en el
/// historial del shell o en la lista de procesos).
pub fn read_password_from_stdin() -> Result<String, CliError> {
    let mut buffer = String::new();
    std::io::stdin()
        .read_to_string(&mut buffer)
        .map_err(|error| CliError::Config(format!("no se pudo leer la contraseña: {error}")))?;
    // Se admite tanto la línea única como un pipe con salto de línea final.
    let password = buffer.lines().next().unwrap_or_default().to_string();
    if password.is_empty() {
        return Err(CliError::Config(
            "no se recibió contraseña por la entrada estándar".into(),
        ));
    }
    Ok(password)
}

/// Restablece la contraseña de un usuario (operador con acceso al servidor).
/// Revoca todas sus sesiones.
pub fn reset_password(
    path: &Path,
    username: &str,
    password: &str,
    cost: u32,
) -> Result<(), CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let repo = UserRepository::new(db.connection());
    let user = repo
        .get_by_username(username.trim())?
        .ok_or_else(|| CliError::Config(format!("el usuario '{username}' no existe")))?;
    let password = loan_domain::validators::validate_password(password)
        .map_err(|error| CliError::Config(error.to_string()))?;
    let hash = bcrypt::hash(password, cost)
        .map_err(|error| CliError::Config(format!("no se pudo hashear: {error}")))?;
    repo.update_password(user.id, &hash)?;
    repo.revoke_user_sessions(user.id, None)?;
    Ok(())
}

/// Desactiva el 2FA de un usuario y revoca sus sesiones.
pub fn reset_two_factor(path: &Path, username: &str) -> Result<(), CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let repo = UserRepository::new(db.connection());
    let user = repo
        .get_by_username(username.trim())?
        .ok_or_else(|| CliError::Config(format!("el usuario '{username}' no existe")))?;
    repo.disable_totp(user.id)?;
    repo.revoke_user_sessions(user.id, None)?;
    Ok(())
}

/// Lista los usuarios registrados (sin exponer hashes ni secretos).
pub fn list(path: &Path) -> Result<Vec<UserSummary>, CliError> {
    let mut db = Database::open(path)?;
    db.migrate()?;
    let mut statement = db
        .connection()
        .prepare("SELECT id, username, is_active, totp_enabled FROM usuarios ORDER BY id")?;
    let rows = statement.query_map([], |row| {
        Ok(UserSummary {
            id: row.get(0)?,
            username: row.get(1)?,
            is_active: row.get::<_, Option<i64>>(2)?.unwrap_or(1) != 0,
            totp_enabled: row.get::<_, Option<i64>>(3)?.unwrap_or(0) != 0,
        })
    })?;
    rows.collect::<Result<Vec<_>, _>>().map_err(Into::into)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn creates_and_lists_users_with_validation() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        let id = create(&path, "Admin", "clave12345", 4, false).unwrap();
        assert!(id > 0);

        let users = list(&path).unwrap();
        assert_eq!(users.len(), 1);
        assert_eq!(users[0].username, "admin");
        assert!(users[0].is_active);
        assert!(!users[0].totp_enabled);

        // Duplicado y contraseñas débiles se rechazan.
        assert!(create(&path, "admin", "clave12345", 4, false).is_err());
        assert!(create(&path, "otro", "corta", 4, false).is_err());
        assert!(create(&path, "otro", "sinNumeros", 4, false).is_err());
        assert!(create(&path, "a b", "clave12345", 4, false).is_err());
    }

    #[test]
    fn reset_password_and_two_factor() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        create(&path, "ana", "clave12345", 4, true).unwrap();
        reset_password(&path, "ana", "otraClave99", 4).unwrap();
        let users = list(&path).unwrap();
        assert_eq!(users.len(), 1);
        let db = Database::open(&path).unwrap();
        let hash: String = db
            .connection()
            .query_row("SELECT password_hash FROM usuarios", [], |row| row.get(0))
            .unwrap();
        assert!(bcrypt::verify("otraClave99", &hash).unwrap());
        assert!(!bcrypt::verify("clave12345", &hash).unwrap());

        reset_two_factor(&path, "ana").unwrap();
        assert!(reset_two_factor(&path, "nadie").is_err());
        assert!(reset_password(&path, "ana", "corta", 4).is_err());
    }

    #[test]
    fn password_hash_is_bcrypt() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("db.sqlite");
        create(&path, "ana", "clave12345", 4, false).unwrap();
        let db = Database::open(&path).unwrap();
        let hash: String = db
            .connection()
            .query_row("SELECT password_hash FROM usuarios", [], |row| row.get(0))
            .unwrap();
        assert!(hash.starts_with("$2"));
        assert!(bcrypt::verify("clave12345", &hash).unwrap());
        assert!(!hash.contains("clave12345"));
    }
}
