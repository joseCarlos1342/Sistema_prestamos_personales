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
Convenience script that activates virtual environment and starts the application. Note: Update the path in the .bat file to match your project location.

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
- **36+ HTML templates** with responsive design and WCAG 2.1 accessibility
- **Progressive Web App (PWA)** with service worker (`static/sw.js`) and manifest (`static/manifest.json`)
- **JavaScript modules**: Real-time validation, search system, performance optimization
- **Modern CSS architecture**: ITCSS + BEM methodology with design system
  - **Core styles**: Variables, themes, reset, typography, layout utilities, motion
  - **Component library**: Modular CSS components (buttons, forms, tables, cards, etc.)
  - **Design tokens**: Fluid typography, responsive breakpoints, crisis states
  - **Accessibility**: WCAG 2.2 AA compliant with focus management and reduced motion support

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

## Important Development Notes

### Code Conventions
- Follow existing patterns in the codebase - the system is well-architected with clear separation of concerns
- Use existing utilities in `utils.py` for business logic calculations and formatting
- Maintain the established security patterns from `security_middleware.py`
- Follow the database access patterns established in `db.py` with proper transaction handling

### Key Development Patterns
- **Route Structure**: All routes are in `app.py` with over 65 endpoints following RESTful patterns
- **Database Access**: Use context managers from `db.py` for all database operations
- **Authentication**: All protected routes use `@login_required` decorator from `auth.py`
- **Caching**: Utilize `cache_manager.py` for performance-critical operations
- **Error Handling**: Follow established patterns with proper flash messages and logging

### PWA Considerations
- Service worker is at `static/sw.js` - modifications affect offline functionality
- PWA manifest at `static/manifest.json` defines app behavior when installed
- Icons directory at `static/icons/` contains various sizes for different platforms

### Frontend Development Patterns
- **CSS Architecture**: Follow ITCSS + BEM methodology documented in `static/css/README.md`
- **Component Creation**: Use BEM naming (`block__element--modifier`) and include in appropriate CSS files
- **Responsive Design**: Mobile-first approach with fluid design tokens and breakpoints
- **Theme System**: Support for light/dark themes and crisis states (`data-theme`, `data-crisis` attributes)
- **Performance**: Critical CSS inlined, component styles loaded on demand

## Database Management

### Key Database Files
- `database.sqlite`: Main application database (18 tables)
- `security_logs.json`: Security audit trail and login tracking
- `login_counter.json`: Failed login attempt monitoring

### Database Migrations
The system uses automatic migrations executed at startup in `app.py`:
- All migration functions are in `db.py` and follow the pattern `migrar_*`
- Run `python -c "from db import crear_base_datos; crear_base_datos()"` to initialize from scratch

## Dependencies and Tech Stack

### Core Backend Dependencies (from requirements.txt)
- **Flask 2.3+**: Core web framework with 65+ routes
- **bcrypt 4.0+**: Secure password hashing
- **ReportLab 4.0+**: Professional PDF generation
- **python-dateutil**: Advanced date/time calculations
- **psutil 7.0+**: System resource monitoring
- **Pillow 11.3+**: Image processing for icons/assets
- **Flask-Session & Flask-WTF**: Session management and form handling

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
- All business routes are centralized in `app.py` (65+ endpoints)
- Database layer is completely abstracted in `db.py` with context managers for all operations
- Authentication logic is isolated in `auth.py` with decorators
- Utilities for loan calculations are in `utils.py`
- Security middleware handles rate limiting and validation
- Frontend assets organized in `static/` with CSS following ITCSS architecture
- Templates in `templates/` with consistent base template inheritance