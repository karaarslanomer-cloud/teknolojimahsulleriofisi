# Overview

This is a multi-user price tracking bot application built with Streamlit that monitors product prices on 11 major Turkish e-commerce platforms. The application features secure user authentication with email verification, password hashing, and role-based access control. Users can track products, monitor stock availability, receive notifications when prices drop or items come back in stock, and manage their personal watchlists. The first registered user automatically becomes the administrator with access to user management features.

# Recent Changes (Nov 2025)

## User Experience Enhancements (Nov 1, 2025)
- **"Beni Hatırla" Feature**: Login page now includes persistent login checkbox
  - Checked: 30-day session duration
  - Unchecked: 1-day session duration
  - Uses existing session_token system with flexible expiration
- **Password Reset System**: Complete "Şifremi Unuttum" (Forgot Password) workflow
  - Email-based verification with 6-digit code (30-minute expiration)
  - Secure password reset flow with code validation
  - Uses existing email_verification_codes table for consistency
  - Includes "Geri Dön" (Go Back) and "Yeni Kod Gönder" (Resend Code) options
- **UI Reorganization**: Improved product management layout
  - Product addition form moved to top of page
  - Product list displayed below form
  - Better visual separation with divider

## E-commerce Site Compatibility Update (Nov 1, 2025)
- **Working Sites (6/11)**: After testing, 6 major e-commerce platforms are fully functional
  - ✅ **Trendyol**: Updated selectors for campaign prices ("Sepette" pricing) - `campaign-price-wrapper`, `campaign-price-content`
  - ✅ **Amazon.com.tr**: All selectors working correctly
  - ✅ **N11**: Updated with `unf-p-summary-price` and `price-cover` selectors
  - ✅ **PTT AVM**: Updated with Tailwind CSS classes `text-eGreen-700`, `font-semibold`
  - ✅ **Idefix**: Working reliably
  - ✅ **PT.com.tr**: Working reliably
- **Non-Working Sites (5/11)**: Anti-bot protections prevent scraping
  - ❌ **Hepsiburada**: 403 Forbidden (security verification)
  - ❌ **MediaMarkt**: Cloudflare Interactive Challenge
  - ❌ **Itopya**: Cloudflare Bot Management
  - ❌ **Vatan Bilgisayar**: Cloudflare Bot Management
  - ❌ **Teknosa**: JavaScript-rendered dynamic content

## Persistent Session Management (Nov 1, 2025)
- **Session Token System**: 30-day persistent sessions that survive browser refreshes
- **Automatic Login**: Users stay logged in even after closing/refreshing the browser
- **Token Storage**: Secure session tokens stored in database with expiration dates
- **URL-Based Sessions**: Session token stored in URL query parameters for persistence
- **Security**: Tokens are deactivated on logout and expired tokens are automatically rejected

## Enhanced Price Scraping (Nov 1, 2025)
- **Multi-Selector Fallback**: Each e-commerce site has 4-9 fallback CSS selectors
- **Improved Reliability**: Better price extraction across 6 supported platforms
- **Enhanced Selectors for**: Trendyol (campaign pricing), N11 (new UI), PTT AVM (Tailwind CSS), Idefix
- **Meta Tag Support**: Added support for product:price:amount meta tags
- **Graceful Degradation**: Falls back to generic selectors if site-specific ones fail

## UX Improvements (Nov 1, 2025)
- **Auto-Refresh on Add**: Page automatically refreshes and scrolls to top after adding product
- **Success Feedback**: Balloon animation and success message when adding products
- **Validation**: Form validates all fields before submission

## User Authentication System
- Added complete user registration and login system
- Email verification with 6-digit codes (30-minute expiration)
- Secure password hashing using bcrypt algorithm
- Session management with Streamlit session state
- Admin role automatically assigned to first user
- User-specific product lists (each user sees only their own products)
- Admin panel for managing all users and viewing all products
- Migration system to assign legacy products to admin user

## Invitation Code System (Nov 1, 2025)
- **Invitation-only registration**: New users require a valid invitation code to register (except first user who becomes admin)
- **Admin-controlled invitations**: Only administrators can generate invitation codes
- **Configurable codes**: Each code has:
  - Maximum usage limit (1-1000 uses)
  - Optional expiration date (0-365 days, or unlimited)
  - Can be deactivated by admin at any time
- **Automatic tracking**: System tracks code usage count and prevents overuse
- **Admin panel integration**: New "Davetiye Kodları" tab shows all codes, their status, and usage statistics
- **Security**: Prevents spam accounts and ensures controlled user growth

## Stock Tracking Feature
- Added stock monitoring for out-of-stock products
- Automatic notifications when products come back in stock
- Stock status display in product list
- Both email and Telegram notifications for stock alerts

# User Preferences

Preferred communication style: Simple, everyday language.

# System Architecture

## Frontend Architecture
- **Framework**: Streamlit web framework
- **Layout**: Wide layout configuration for better data visualization
- **Rationale**: Streamlit was chosen for rapid development and built-in UI components that simplify creating interactive dashboards without extensive frontend code

## Backend Architecture
- **Language**: Python 3.x
- **Database**: SQLite3 for local data persistence
- **Data Storage Location**: `data/` directory for database files
- **Rationale**: SQLite provides a lightweight, serverless solution suitable for single-user or small-scale deployments without requiring external database setup

## Authentication & Security
- **Password Hashing**: Passlib with bcrypt algorithm for secure password storage
- **Email Verification System**: 
  - 6-digit random code generation
  - 30-minute expiration time
  - Codes stored securely in database, never displayed in UI
  - Resend mechanism for expired/lost codes
  - Mandatory email verification before account activation
- **Invitation Code System**:
  - Random 8-character alphanumeric codes (uppercase)
  - Admin-only code generation
  - Configurable max uses and expiration dates
  - Automatic usage tracking and validation
  - Prevents unauthorized registrations
- **Session Management**: Streamlit's session state for user sessions
- **Role-Based Access Control**: Admin vs. regular user permissions
- **Database Security**: 
  - Foreign key constraints for data integrity
  - User-specific data isolation (users can only see their own products)
  - Admin-only access to user management features
- **Rationale**: Bcrypt provides industry-standard password security with salt and adaptive hashing. Email verification prevents fake accounts and ensures contact information validity. Invitation codes control user growth and prevent spam. Role-based access allows for secure multi-user deployment

## Web Scraping
- **Primary Tool**: BeautifulSoup (bs4) for HTML parsing
- **HTTP Requests**: Requests library for fetching product pages
- **Target Platforms**: Trendyol and Amazon e-commerce sites
- **Rationale**: BeautifulSoup offers flexible and reliable HTML parsing for extracting product information from diverse page structures

## Notification System
- **Email Notifications**: SMTP with Gmail (port 587, TLS encryption)
- **Telegram Notifications**: Telegram Bot API integration
- **Message Format**: HTML-formatted emails for rich content presentation
- **Rationale**: Dual notification channels provide flexibility - email for detailed updates and Telegram for instant mobile alerts

## File System Management
- **Directory Creation**: Automatic creation of `data/` directory using `os.makedirs()` with `exist_ok=True`
- **Problem Solved**: Prevents `sqlite3.OperationalError` when database directory doesn't exist
- **Rationale**: Ensures application can initialize properly on first run without manual setup

# External Dependencies

## Python Libraries
- **streamlit**: Web application framework
- **sqlite3**: Database management (Python standard library)
- **passlib**: Password hashing and verification
- **beautifulsoup4 (bs4)**: HTML parsing for web scraping
- **requests**: HTTP client for fetching web pages
- **smtplib**: Email sending (Python standard library)
- **email.mime**: Email message construction (Python standard library)

## External Services
- **Gmail SMTP Server**: `smtp.gmail.com:587` for sending email notifications
  - Requires Gmail account credentials
  - Uses TLS encryption for secure transmission
  
- **Telegram Bot API**: `https://api.telegram.org/bot{token}/sendMessage`
  - Requires bot token from BotFather
  - Requires user chat ID for message delivery

## E-commerce Platforms (6 Working Sites, 5 Blocked)

### ✅ Working Sites (6)
1. **Trendyol** - Turkey's leading e-commerce platform - Supports campaign pricing
2. **Amazon.com.tr** - Amazon Turkey - Fully functional
3. **N11** - Popular Turkish shopping site - New UI selectors implemented
4. **PTT AVM** - Turkish postal service marketplace - Tailwind CSS support
5. **Idefix** - Book and media retailer - Stable and reliable
6. **PT.com.tr** - Technology retailer - Working correctly

### ❌ Blocked Sites (5)
7. **Hepsiburada** - Blocked by security verification (403 Forbidden)
8. **MediaMarkt** - Blocked by Cloudflare Interactive Challenge
9. **Vatan Bilgisayar** - Blocked by Cloudflare Bot Management
10. **Teknosa** - JavaScript-rendered content (requires browser automation)
11. **Itopya** - Blocked by Cloudflare Bot Management

**Note**: The 6 working platforms cover most popular products in Turkey. Bot protections (Cloudflare, JavaScript rendering) on other sites prevent simple HTTP scraping. These limitations are due to anti-bot measures deployed by the e-commerce platforms themselves.

# Database Schema

## Tables
- **users**: User accounts (id, email, password_hash, is_verified, is_admin, created_at, last_login)
- **email_verification_codes**: Email verification tokens (id, user_id, code, created_at, expires_at, is_used)
- **invitation_codes**: Admin-generated invitation codes (id, code, created_by, max_uses, current_uses, created_at, expires_at, is_active)
- **session_tokens**: Persistent login sessions (id, user_id, token, created_at, expires_at, is_active)
- **urunler** (products): Tracked products (id, user_id, isim, url, hedef_fiyat, stok_takip, son_stok_durumu)

## Relationships
- Products are linked to users via user_id foreign key
- Verification codes are linked to users via user_id foreign key
- Invitation codes are linked to admin users via created_by foreign key
- Session tokens are linked to users via user_id foreign key
- Legacy products (user_id NULL) are migrated to admin on first admin login

## Registration Flow
1. User enters email, password, and invitation code on registration page
2. System validates invitation code (checks if active, not expired, not over usage limit)
3. If valid, creates user account with hashed password
4. Increments invitation code usage count
5. Sends email verification code to user
6. User verifies email within 30 minutes
7. Account activated and user can login