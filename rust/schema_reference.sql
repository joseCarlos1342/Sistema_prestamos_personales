CREATE TABLE prestamos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_cliente TEXT NOT NULL,
            monto REAL NOT NULL,
            interes REAL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            cuotas INTEGER DEFAULT 1,
            frecuencia_pago TEXT DEFAULT 'mensual'
        , fecha_vencimiento TEXT DEFAULT NULL, interes_mora_condonado REAL DEFAULT 0, interes_corriente_condonado REAL DEFAULT 0, estado TEXT DEFAULT 'activo', capital_condonado REAL DEFAULT 0);
CREATE TABLE sqlite_sequence(name,seq);
CREATE TABLE abonos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prestamo_id INTEGER NOT NULL,
            monto REAL NOT NULL,
            fecha TEXT NOT NULL,
            observaciones TEXT,
            tipo TEXT DEFAULT 'capital', monto_capital REAL DEFAULT NULL, monto_interes REAL DEFAULT NULL, monto_interes_mora REAL DEFAULT NULL, monto_interes_extra REAL DEFAULT 0,
            FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
        );
CREATE TABLE logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL,
                accion TEXT NOT NULL,
                detalle TEXT
            , datos_json TEXT);
CREATE TABLE config_riesgo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                valor REAL NOT NULL,
                descripcion TEXT,
                fecha_actualizacion TEXT NOT NULL
            );
CREATE TABLE prestamos_riesgo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_id INTEGER NOT NULL,
                nivel_riesgo TEXT NOT NULL,
                dias_atraso INTEGER,
                probabilidad_impago REAL,
                fecha_clasificacion TEXT NOT NULL,
                razon_clasificacion TEXT,
                FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
            );
CREATE TABLE clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL UNIQUE,
                fecha_registro TEXT NOT NULL,
                puntaje_crediticio INTEGER DEFAULT 500,
                categoria_riesgo TEXT DEFAULT 'MEDIO',
                total_prestamos_historicos INTEGER DEFAULT 0,
                total_abonado_historico REAL DEFAULT 0,
                promedio_dias_pago REAL DEFAULT 0,
                prestamos_finalizados INTEGER DEFAULT 0,
                prestamos_activos INTEGER DEFAULT 0,
                ultimo_prestamo TEXT,
                observaciones_cliente TEXT,
                fecha_ultima_actualizacion TEXT
            );
CREATE TABLE historial_puntajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                puntaje_anterior INTEGER,
                puntaje_nuevo INTEGER,
                motivo TEXT,
                fecha_cambio TEXT NOT NULL,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id)
            );
CREATE TABLE consolidaciones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_consolidado_id INTEGER NOT NULL,
                fecha_consolidacion TEXT NOT NULL,
                usuario TEXT DEFAULT 'sistema',
                observaciones TEXT,
                
                -- Datos de la situación anterior
                total_prestamos_originales INTEGER NOT NULL,
                total_capital_original REAL NOT NULL,
                total_saldo_original REAL NOT NULL,
                promedio_interes_original REAL NOT NULL,
                
                -- Datos de la situación nueva
                nuevo_capital REAL NOT NULL,
                nueva_tasa_interes REAL NOT NULL,
                nuevas_cuotas INTEGER,
                nueva_frecuencia TEXT DEFAULT 'mensual',
                
                -- Beneficios calculados
                ahorro_interes_estimado REAL DEFAULT 0,
                reduccion_cuota_mensual REAL DEFAULT 0,
                
                FOREIGN KEY (prestamo_consolidado_id) REFERENCES prestamos(id)
            );
CREATE TABLE consolidacion_prestamos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                consolidacion_id INTEGER NOT NULL,
                prestamo_original_id INTEGER NOT NULL,
                saldo_al_consolidar REAL NOT NULL,
                interes_original REAL NOT NULL,
                fecha_original TEXT NOT NULL,
                
                FOREIGN KEY (consolidacion_id) REFERENCES consolidaciones(id),
                FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id)
            );
CREATE TABLE movimientos_proyectados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_movimiento TEXT NOT NULL,
                tipo_movimiento TEXT NOT NULL, -- 'INGRESO' o 'EGRESO'
                concepto TEXT NOT NULL,
                monto REAL NOT NULL,
                
                -- Referencias opcionales
                prestamo_id INTEGER DEFAULT NULL,
                cliente_nombre TEXT DEFAULT NULL,
                
                -- Metadatos
                fecha_creacion TEXT NOT NULL,
                es_recurrente INTEGER DEFAULT 0,
                frecuencia_recurrencia TEXT DEFAULT NULL,
                fecha_fin_recurrencia TEXT DEFAULT NULL,
                
                -- Estado
                estado TEXT DEFAULT 'PENDIENTE',
                observaciones TEXT,
                
                FOREIGN KEY (prestamo_id) REFERENCES prestamos(id)
            );
CREATE TABLE configuracion_flujo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parametro TEXT NOT NULL UNIQUE,
                valor TEXT NOT NULL,
                descripcion TEXT,
                fecha_actualizacion TEXT NOT NULL
            );
CREATE TABLE alertas_flujo (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_alerta TEXT NOT NULL,
                tipo_alerta TEXT NOT NULL,
                titulo TEXT NOT NULL,
                mensaje TEXT NOT NULL,
                monto_involucrado REAL DEFAULT NULL,
                fecha_generacion TEXT NOT NULL,
                estado TEXT DEFAULT 'ACTIVA',
                prioridad INTEGER DEFAULT 1
            );
CREATE TABLE usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login TIMESTAMP,
                    is_active BOOLEAN DEFAULT 1,
                    failed_attempts INTEGER DEFAULT 0,
                    locked_until TIMESTAMP NULL
                , recovery_key_hash BLOB DEFAULT NULL, recovery_key_created_at TIMESTAMP DEFAULT NULL, totp_secret TEXT DEFAULT NULL, totp_enabled INTEGER DEFAULT 0, totp_backup_codes TEXT DEFAULT NULL, totp_verified_at TIMESTAMP DEFAULT NULL, totp_last_used_at INTEGER DEFAULT NULL);
CREATE TABLE security_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    question TEXT NOT NULL,
                    answer_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                );
CREATE TABLE security_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    token TEXT UNIQUE NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    used BOOLEAN DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                );
CREATE TABLE security_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NULL,
                    action TEXT NOT NULL,
                    ip_address TEXT,
                    user_agent TEXT,
                    success BOOLEAN NOT NULL,
                    details TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES usuarios (id)
                );
CREATE TABLE active_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                session_token TEXT NOT NULL UNIQUE,
                ip_address TEXT,
                user_agent TEXT,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                is_active INTEGER DEFAULT 1
            , remember_me INTEGER DEFAULT 0);
CREATE TABLE sqlite_stat1(tbl,idx,stat);
CREATE TABLE refinanciamientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prestamo_original_id INTEGER NOT NULL,
                prestamo_refinanciado_id INTEGER NOT NULL,
                fecha_refinanciamiento TEXT NOT NULL,
                usuario TEXT DEFAULT 'sistema',
                observaciones TEXT,

                -- Datos del préstamo original
                saldo_pendiente_original REAL NOT NULL,
                interes_original REAL NOT NULL,
                cuotas_restantes_original INTEGER,

                -- Capital adicional agregado
                capital_adicional REAL DEFAULT 0,

                -- Datos del nuevo préstamo
                nuevo_capital_total REAL NOT NULL,
                nueva_tasa_interes REAL NOT NULL,
                nuevas_cuotas INTEGER,
                nueva_frecuencia TEXT DEFAULT 'mensual',

                -- Beneficios/diferencias calculados
                diferencia_tasa REAL DEFAULT 0,
                ahorro_interes_estimado REAL DEFAULT 0,
                reduccion_cuota_estimada REAL DEFAULT 0,

                FOREIGN KEY (prestamo_original_id) REFERENCES prestamos(id),
                FOREIGN KEY (prestamo_refinanciado_id) REFERENCES prestamos(id)
            );
CREATE TABLE movimientos_flujo_caja (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_movimiento TEXT NOT NULL,
            tipo_movimiento TEXT NOT NULL, -- INGRESO, EGRESO
            concepto TEXT NOT NULL,
            monto REAL NOT NULL,
            cliente_nombre TEXT,
            observaciones TEXT,
            es_automatico INTEGER DEFAULT 0,
            esta_obsoleto INTEGER DEFAULT 0
        );
CREATE TABLE alertas_flujo_caja (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            mensaje TEXT NOT NULL,
            fecha TEXT NOT NULL,
            leida INTEGER DEFAULT 0
        );
CREATE TABLE configuracion (
            clave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );
CREATE TABLE snapshots_mora (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mes TEXT NOT NULL UNIQUE,
            count_30 INTEGER DEFAULT 0,
            count_60 INTEGER DEFAULT 0,
            count_90 INTEGER DEFAULT 0,
            fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
CREATE INDEX idx_clientes_nombre ON clientes(nombre);
CREATE INDEX idx_clientes_puntaje ON clientes(puntaje_crediticio);
CREATE INDEX idx_historial_cliente ON historial_puntajes(cliente_id);
CREATE INDEX idx_consolidaciones_fecha 
            ON consolidaciones(fecha_consolidacion)
        ;
CREATE INDEX idx_consolidacion_prestamos_consolidacion 
            ON consolidacion_prestamos(consolidacion_id)
        ;
CREATE INDEX idx_consolidacion_prestamos_original 
            ON consolidacion_prestamos(prestamo_original_id)
        ;
CREATE INDEX idx_movimientos_fecha ON movimientos_proyectados(fecha_movimiento);
CREATE INDEX idx_movimientos_tipo ON movimientos_proyectados(tipo_movimiento);
CREATE INDEX idx_movimientos_estado ON movimientos_proyectados(estado);
CREATE INDEX idx_alertas_fecha ON alertas_flujo(fecha_alerta);
CREATE INDEX idx_alertas_estado ON alertas_flujo(estado);
CREATE INDEX idx_prestamos_fecha_vencimiento 
            ON prestamos (fecha_vencimiento)
        ;
CREATE INDEX idx_abonos_prestamo_fecha 
            ON abonos (prestamo_id, fecha)
        ;
CREATE INDEX idx_prestamos_cliente 
            ON prestamos (nombre_cliente)
        ;
CREATE INDEX idx_prestamos_fecha 
            ON prestamos (fecha)
        ;
CREATE INDEX idx_prestamos_cliente_fecha 
            ON prestamos (nombre_cliente, fecha_vencimiento)
        ;
CREATE INDEX idx_abonos_fecha_tipo 
            ON abonos (fecha, tipo)
        ;
CREATE INDEX idx_clientes_categoria 
            ON clientes (categoria_riesgo)
        ;
CREATE INDEX idx_prestamos_cliente_monto 
            ON prestamos (nombre_cliente, monto)
        ;
CREATE INDEX idx_refinanciamientos_fecha
            ON refinanciamientos(fecha_refinanciamiento)
        ;
CREATE INDEX idx_refinanciamientos_original
            ON refinanciamientos(prestamo_original_id)
        ;
CREATE INDEX idx_refinanciamientos_nuevo
            ON refinanciamientos(prestamo_refinanciado_id)
        ;
CREATE INDEX idx_prestamos_estado 
                    ON prestamos(estado)
                ;
CREATE INDEX idx_abonos_prestamo_id ON abonos(prestamo_id);
CREATE INDEX idx_logs_fecha ON logs(fecha);
CREATE INDEX idx_active_sessions_token ON active_sessions(session_token);
CREATE TABLE rate_limit_events (
                            identifier TEXT NOT NULL,
                            endpoint TEXT NOT NULL,
                            created_at REAL NOT NULL
                        );
CREATE INDEX idx_rate_limit_events_lookup
                        ON rate_limit_events (identifier, endpoint, created_at)
                        ;
CREATE INDEX idx_abonos_prestamo_fecha_id ON abonos(prestamo_id, fecha, id);
CREATE INDEX idx_consolidaciones_nuevo ON consolidaciones(prestamo_consolidado_id);
CREATE TABLE schema_meta (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version INTEGER NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
