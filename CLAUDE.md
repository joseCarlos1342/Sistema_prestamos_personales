# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Quick Installation (Recommended)
```bash
python setup.py
```
Automated installer that sets up everything: virtual environment, dependencies, configuration, and database.

**From VS Code:** Open `setup.py` → Right click → "Run Python File in Terminal"

### Running the Application
```bash
python app.py
```
The application runs on `http://localhost:5000` by default (configurable via PORT environment variable).

### Alternative WSGI Entry Point
```bash
python wsgi.py
```
**Status**: Updated to use factory pattern - wsgi.py now references a factory pattern but may require restructuring. Use `python app.py` for all deployments until refactoring is complete.

### Windows Batch Script
```cmd
gestion_de_creditos.bat
```
Convenience script that automatically detects its location, activates virtual environment, and starts the application. No manual configuration needed.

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

# Copy environment configuration
cp .env.example .env
# Edit .env file with your specific configuration
```

### Testing and Validation
```bash
# Database optimization test
python db_optimizer.py

# Optimization manager test
python optimization_manager.py

# Security validation
python security_validator.py

# Verify dependencies
pip check

# Test application import
python -c "import app; print('✅ Application ready')"
```

## Architecture Overview

### Core Application Structure
- **app.py**: Main Flask application with 74 routes handling all business logic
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
- **audit_system.py**: Advanced audit system with encrypted event logging
- **secure_backup.py**: Encrypted database backup and restoration system
- **secure_logger.py**: Encrypted logging system for sensitive information
- **security_monitor.py**: Real-time security monitoring and threat detection
- **validators.py**: Consolidated validation module with input sanitization and business entity validation
- **logger.py**: Application logging configuration and utilities
- **safe_math.py**: Safe mathematical operations for financial calculations
- **app_constants.py**: Application-wide constants and configuration values
- **permissions.py**: Role-based access control and permission management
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
- **38 HTML templates** with responsive design and WCAG 2.1 accessibility
  - Includes audit system templates (`audit_dashboard.html`, `audit_search.html`)
  - Backup management template (`secure_backup_panel.html`)
- **Progressive Web App (PWA)** with service worker (`static/sw.js`) and manifest (`static/manifest.json`)
- **JavaScript modules**: Real-time validation, search system, performance optimization, CSRF helper
- **Modern CSS architecture**: ITCSS + BEM methodology with design system
  - **Core styles**: Variables, themes, reset, typography, layout utilities, motion
  - **Component library**: Modular CSS components (buttons, forms, tables, cards, etc.)
  - **Page-specific styles**: 35 page-specific CSS files in `static/css/pages/`
  - **Design tokens**: Fluid typography, responsive breakpoints, crisis states
  - **Accessibility**: WCAG 2.2 AA compliant with focus management and reduced motion support

### Security Implementation
- **Multi-layer authentication**: bcrypt hashing, security questions, session management
- **Rate limiting**: 20 requests/hour for sensitive endpoints via middleware
- **Input validation**: Comprehensive sanitization of all user inputs
- **Security headers**: HSTS, CSP, X-Frame-Options
- **Audit logging**: Complete action tracking with security_logs.json
- **Audit System**: Advanced encrypted audit trail with search capabilities
  - Encrypted event logging via `audit_system.py`
  - Web-based audit dashboard (`/audit/dashboard`)
  - Searchable audit logs with filtering (`/audit/search`)
  - Tracks all CRUD operations, authentication events, and administrative actions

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

### Environment Configuration
Environment variables are configured via `.env` file (copy from `.env.example`):
- `FLASK_ENV`: development/production/testing
- `SECRET_KEY`: Cryptographic key for sessions (generate with `python -c "import secrets; print(secrets.token_hex(32))"`)
- `DATABASE_PATH`: Path to SQLite database file
- `PORT`: Application port (default 5000)
- `HOST`: Host address (default 0.0.0.0)
- `DIAS_ALERTA`: Days ahead for payment alerts (default 3)
- `ADMIN_USERNAME`: Initial admin username (leave empty for forced setup)
- `ADMIN_PASSWORD`: Initial admin password (leave empty for forced setup)
- `FORCE_INITIAL_SETUP`: Forces secure setup on first run (recommended for production)

### Performance Optimizations
- Database connection pooling and query optimization
- LRU caching for frequently accessed data
- Lazy loading and progressive enhancement in frontend
- Automated database maintenance and cleanup routines

## Important Development Notes

### Code Conventions
- Follow existing patterns in the codebase - the system is well-architected with clear separation of concerns
- Use existing utilities in `utils.py` for business logic calculations and formatting
- Maintain the established security patterns from `security_middleware.py`
- Follow the database access patterns established in `db.py` with proper transaction handling

### Key Development Patterns
- **Route Structure**: All routes are in `app.py` with 74 endpoints following RESTful patterns
- **Database Access**: Use context managers from `db.py` for all database operations
- **Authentication**: All protected routes use `@login_required` decorator from `auth.py`
- **Caching**: Utilize `cache_manager.py` for performance-critical operations
- **Error Handling**: Follow established patterns with proper flash messages and logging
- **Validation**: Use `validators.py` for all input sanitization and business validation (consolidated module)

### PWA Considerations
- Service worker is at `static/sw.js` - modifications affect offline functionality
- PWA manifest at `static/manifest.json` defines app behavior when installed
- Icons directory at `static/icons/` contains various sizes for different platforms

### Frontend Development Patterns
- **CSS Architecture**: ITCSS + BEM methodology with modular component system
- **Component Creation**: Use BEM naming (`block__element--modifier`) and include in appropriate CSS files
- **Page-specific Styles**: Located in `static/css/pages/` directory (35 page-specific CSS files)
- **Responsive Design**: Mobile-first approach with fluid design tokens and breakpoints
- **Theme System**: Support for light/dark themes and crisis states (`data-theme`, `data-crisis` attributes)
- **Performance**: Critical CSS inlined, component styles loaded on demand
- **JavaScript Modules**: Organized in `static/js/` with utilities like CSRF helper, keyboard shortcuts, lazy loading

## Database Management

### Key Database Files
- `database.sqlite`: Main application database (18 tables)
- `security_logs.json`: Security audit trail and login tracking
- `login_counter.json`: Failed login attempt monitoring

### Database Migrations
The system uses automatic migrations executed at startup in `app.py`:
- All migration functions are in `db.py` and follow the pattern `migrar_*`
- Run `python -c "from db import crear_base_datos; crear_base_datos()"` to initialize from scratch

## Deployment

### Heroku Deployment
```bash
# Procfile provided for Heroku deployment
git push heroku main
```
**Note**: The Procfile runs `python app.py` directly, not through wsgi.py

### Production WSGI
**Important**: wsgi.py is non-functional (references non-existent `prestamos` module).
- **Always use `python app.py`** as the entry point for all deployments
- The application includes production-ready configuration in `config.py`

### Environment Variables for Production
Required environment variables (see `.env.example`):
- `SECRET_KEY`: Generate with `python -c "import secrets; print(secrets.token_hex(32))"`
- `FLASK_ENV=production`
- Database and backup configurations

## Dependencies and Tech Stack

### Core Backend Dependencies (from requirements.txt)
- **Flask 2.3+**: Core web framework with 74 routes
- **bcrypt 4.0+**: Secure password hashing
- **ReportLab 4.0+**: Professional PDF generation
- **python-dateutil**: Advanced date/time calculations
- **psutil 7.0+**: System resource monitoring
- **Pillow 11.3+**: Image processing for icons/assets
- **Flask-Session & Flask-WTF**: Session management and form handling
- **python-dotenv**: Environment variable management
- **cryptography 43.0+**: Encryption for backup and logging systems

### Development and Testing
- **No formal test framework**: Use individual module execution for validation
- **Module testing**: Each core module can be run standalone for verification
- **Dependency validation**: Use `pip check` to verify package integrity

## Important Development Instructions

### Core Principles
- Follow existing patterns - the system has clear separation of concerns
- Use existing utilities in `utils.py` for financial calculations
- Maintain security patterns established in `security_middleware.py`
- All database operations must use context managers from `db.py`

### File Structure Conventions
- All business routes are centralized in `app.py` (74 endpoints)
- Database layer is completely abstracted in `db.py` with context managers for all operations
- Authentication logic is isolated in `auth.py` with decorators
- Utilities for loan calculations are in `utils.py`
- Security middleware handles rate limiting and validation
- Input validation consolidated in `validators.py` module
- Frontend assets organized in `static/` with CSS following ITCSS architecture
- Templates in `templates/` (38 files) with consistent base template inheritance

## Default Credentials and Security

### Default Login
**Username**: `admin`  
**Password**: `55118189`

**CRITICAL**: Change these default credentials immediately in production:
1. Login with default credentials
2. Navigate to profile/change password
3. Set a strong password
4. Consider creating additional user accounts with appropriate permissions

### Security Files
- `security_logs.json`: Tracks all login attempts, security events, and administrative actions
- `login_counter.json`: Monitors failed login attempts for rate limiting
- Both files are created automatically and should be monitored in production

### Production Security Checklist
- [ ] Change default admin credentials
- [ ] Set strong `SECRET_KEY` in environment variables
- [ ] Enable HTTPS (application has security headers configured)
- [ ] Configure regular database backups using encrypted backup system
- [ ] Monitor security logs regularly (`security_logs.json`)
- [ ] Review audit logs in admin panel for suspicious activity
- [ ] Configure proper session timeout values in `.env`

## Additional Documentation

For detailed information on specific aspects of the system, refer to:

- **Architecture**: `docs/ARCHITECTURE.md` - Comprehensive architectural overview with diagrams
- **Deployment**: `docs/DEPLOYMENT.md` - Complete deployment guide for various platforms
- **API Reference**: `docs/API_REFERENCE.md` - Full API documentation with examples
- **Security**: `docs/SECURITY.md` - Security implementation details
- **Contributing**: `docs/CONTRIBUTING.md` - Development contribution guidelines
- **Troubleshooting**: `docs/TROUBLESHOOTING.md` - Common issues and solutions
- **Changelog**: `docs/CHANGELOG.md` - Version history and updates
