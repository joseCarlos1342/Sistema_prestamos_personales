//! Clave-valor de configuración persistente (`configuracion`).

use std::collections::BTreeMap;

use rusqlite::{Connection, OptionalExtension, params};

use crate::error::StorageError;

/// Acceso a la tabla `configuracion`.
pub struct ConfigRepository<'a> {
    conn: &'a Connection,
}

impl<'a> ConfigRepository<'a> {
    pub fn new(conn: &'a Connection) -> Self {
        Self { conn }
    }

    /// Lee un valor.
    pub fn get(&self, key: &str) -> Result<Option<String>, StorageError> {
        self.conn
            .query_row(
                "SELECT valor FROM configuracion WHERE clave = ?1",
                [key],
                |row| row.get(0),
            )
            .optional()
            .map_err(Into::into)
    }

    /// Inserta o actualiza un valor.
    pub fn set(&self, key: &str, value: &str) -> Result<(), StorageError> {
        self.conn.execute(
            "INSERT INTO configuracion (clave, valor) VALUES (?1, ?2)
             ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            params![key, value],
        )?;
        Ok(())
    }

    /// Elimina una clave.
    pub fn remove(&self, key: &str) -> Result<bool, StorageError> {
        let changed = self
            .conn
            .execute("DELETE FROM configuracion WHERE clave = ?1", [key])?;
        Ok(changed > 0)
    }

    /// Toda la configuración.
    pub fn all(&self) -> Result<BTreeMap<String, String>, StorageError> {
        let mut stmt = self
            .conn
            .prepare("SELECT clave, valor FROM configuracion ORDER BY clave")?;
        let rows = stmt.query_map([], |row| Ok((row.get(0)?, row.get(1)?)))?;
        let mut map = BTreeMap::new();
        for row in rows {
            let (key, value) = row?;
            map.insert(key, value);
        }
        Ok(map)
    }
}
