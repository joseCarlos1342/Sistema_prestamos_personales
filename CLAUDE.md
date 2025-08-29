# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Running the Application
```bash
python app.py
```
The application runs on `http://localhost:5000` by default (configurable via PORT environment variable).

### Windows Batch Script
```cmd
gestion_de_creditos.bat
```
Convenience script that activates virtual environment and starts the application.

### Database Initialization
```bash
python -c "from db import crear_base_datos; crear_base_datos()"
```

### Environment Setup
```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate

# Activate (Linux/Mac)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Testing Individual Modules
```bash
# Database optimization test
python db_optimizer.py

# Optimization manager test
python optimization_manager.py

# Security validation
python security_validator.py
```

## Architecture Overview

### Core Application Structure
- **app.py**: Main Flask application with 65+ routes handling all business logic
- **db.py**: Comprehensive database layer with optimized SQLite operations and 18 tables
- **auth.py**: Authentication system with bcrypt password hashing and security questions
- **security_middleware.py**: Rate limiting, input validation, and security headers
- **config.py**: Environment-specific configuration management

### Key Modules
- **cache_manager.py**: LRU caching system for performance optimization
- **db_optimizer.py**: Database performance tuning and index management
- **db_pool.py**: Connection pooling for concurrent access
- **optimization_manager.py**: System-wide performance monitoring and optimization
- **security_validator.py**: Security audit and validation framework
- **utils.py**: Business logic utilities for loan calculations and formatting

### Database Schema (SQLite)
18 tables including:
- Core entities: `prestamos`, `clientes`, `abonos`
- Authentication: `usuarios`, `security_questions`, `security_sessions`, `security_logs`
- Session management: `active_sessions`
- Risk analysis: `prestamos_riesgo`, `historial_puntajes`
- Financial projections: `consolidaciones`, `consolidacion_prestamos`, `movimientos_proyectados`
- System monitoring: `logs`, `alertas_flujo`, `configuracion_flujo`

### Frontend Architecture
- **36 HTML templates** with responsive design and WCAG 2.1 accessibility
- **Progressive Web App (PWA)** with service worker (`static/sw.js`)
- **JavaScript modules**: Real-time validation, search system, performance optimization
- **CSS architecture**: Modern flexbox/grid layout with loading states

### Security Implementation
- **Multi-layer authentication**: bcrypt hashing, security questions, session management
- **Rate limiting**: 20 requests/hour for sensitive endpoints via middleware
- **Input validation**: Comprehensive sanitization of all user inputs
- **Security headers**: HSTS, CSP, X-Frame-Options
- **Audit logging**: Complete action tracking with security_logs.json

### Business Logic Features
- **Loan management**: CRUD operations with interest calculations and payment scheduling
- **Risk assessment**: Credit scoring with configurable parameters
- **Cash flow projections**: Financial planning and analysis tools
- **Debt consolidation**: Multi-loan management system
- **Alert system**: Automated notifications for payment due dates and defaults
- **Reporting**: PDF generation with ReportLab for loan documents

### Configuration Management
Environment-specific configs in `config.py`:
- Development: Debug enabled, local database
- Production: Security hardened, external database support
- Testing: Isolated test database

The system uses environment variables for sensitive configuration (SECRET_KEY, database paths, etc.) with secure defaults.

### Performance Optimizations
- Database connection pooling and query optimization
- LRU caching for frequently accessed data
- Lazy loading and progressive enhancement in frontend
- Automated database maintenance and cleanup routines