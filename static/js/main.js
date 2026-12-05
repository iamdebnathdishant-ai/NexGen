/**
 * NexGen – Online Examination Platform
 * Main Client-side Script
 * Handles global theme switching (Light/Dark with localStorage),
 * responsive sidebar drawer, mobile navbar, and subtle UI feedback.
 */

document.addEventListener('DOMContentLoaded', () => {
    // ===================================================================
    // 1. Theme Management (Light / Dark with localStorage)
    // ===================================================================
    const themeToggleBtn = document.getElementById('theme-toggle-btn');
    const themeToggleIcon = document.getElementById('theme-toggle-icon');

    function updateThemeIcon(theme) {
        if (!themeToggleIcon || !themeToggleBtn) return;
        if (theme === 'light') {
            themeToggleIcon.className = 'fa-solid fa-sun';
            themeToggleBtn.setAttribute('title', 'Switch to Dark Mode');
        } else {
            themeToggleIcon.className = 'fa-solid fa-moon';
            themeToggleBtn.setAttribute('title', 'Switch to Light Mode');
        }
    }

    const currentTheme = document.documentElement.getAttribute('data-theme') || 'dark';
    updateThemeIcon(currentTheme);

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener('click', () => {
            const activeTheme = document.documentElement.getAttribute('data-theme') || 'dark';
            const newTheme = activeTheme === 'dark' ? 'light' : 'dark';

            document.documentElement.setAttribute('data-theme', newTheme);
            try {
                localStorage.setItem('nexgen_theme', newTheme);
            } catch (e) {}
            updateThemeIcon(newTheme);
        });
    }

    // ===================================================================
    // 2. Dashboard Sidebar Drawer (Mobile & Tablet)
    // ===================================================================
    const sidebar = document.getElementById('app-sidebar');
    const sidebarToggleBtn = document.getElementById('sidebar-toggle-btn');
    const sidebarCloseBtn = document.getElementById('sidebar-close-btn');
    const sidebarOverlay = document.getElementById('sidebar-overlay');

    function openSidebar() {
        if (sidebar) sidebar.classList.add('open');
        if (sidebarOverlay) sidebarOverlay.classList.add('open');
    }

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (sidebarOverlay) sidebarOverlay.classList.remove('open');
    }

    if (sidebarToggleBtn) {
        sidebarToggleBtn.addEventListener('click', openSidebar);
    }
    if (sidebarCloseBtn) {
        sidebarCloseBtn.addEventListener('click', closeSidebar);
    }
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeSidebar);
    }
    if (sidebar) {
        sidebar.querySelectorAll('.sidebar-link').forEach(link => {
            link.addEventListener('click', closeSidebar);
        });
    }
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeSidebar();
            const nav = document.querySelector('.nav-links');
            if (nav) nav.classList.remove('mobile-open');
        }
    });

    // ===================================================================
    // 3. Auto-dismiss Flash Notifications after 5 seconds
    // ===================================================================
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        setTimeout(() => {
            alert.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
            alert.style.opacity = '0';
            alert.style.transform = 'translateX(16px)';
            setTimeout(() => alert.remove(), 400);
        }, 5000);
    });

    // ===================================================================
    // 4. Interactive Mockup Option Selection on Landing Page
    // ===================================================================
    const mockupOptions = document.querySelectorAll('.mockup-option');
    mockupOptions.forEach(opt => {
        opt.addEventListener('click', () => {
            mockupOptions.forEach(o => o.classList.remove('selected'));
            opt.classList.add('selected');
        });
    });

    // ===================================================================
    // 5. Hero Mockup Countdown Timer Simulation
    // ===================================================================
    const timerElem = document.getElementById('demo-timer');
    if (timerElem) {
        let secondsLeft = 24 * 60 + 35;
        setInterval(() => {
            if (secondsLeft > 0) {
                secondsLeft--;
                const m = Math.floor(secondsLeft / 60);
                const s = secondsLeft % 60;
                timerElem.textContent = `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
            }
        }, 1000);
    }

    // ===================================================================
    // 6. Live System Health Check against Flask API (clean, no glow)
    // ===================================================================
    const statusText = document.getElementById('system-status-text');
    const statusDot = document.getElementById('system-status-dot');

    if (statusText) {
        fetch('/api/status')
            .then(res => res.json())
            .then(data => {
                if (data.database_connected) {
                    statusText.textContent = 'All Systems Operational';
                    if (statusDot) statusDot.style.background = 'var(--success)';
                } else {
                    statusText.textContent = 'Database Configuration Needed';
                    if (statusDot) statusDot.style.background = 'var(--warning)';
                }
            })
            .catch(() => {
                statusText.textContent = 'System Online';
            });
    }

    // ===================================================================
    // 7. Public Mobile Menu Toggle
    // ===================================================================
    const menuToggle = document.getElementById('mobile-menu-toggle');
    const navLinks = document.querySelector('.nav-links');
    if (menuToggle && navLinks) {
        menuToggle.addEventListener('click', () => {
            navLinks.classList.toggle('mobile-open');
        });
        navLinks.querySelectorAll('a').forEach(link => {
            link.addEventListener('click', () => navLinks.classList.remove('mobile-open'));
        });
    }
});
