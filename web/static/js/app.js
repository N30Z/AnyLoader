// AnyLoader Web Interface JavaScript

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text ?? '';
    return div.innerHTML;
}

// Shared language constants (used across multiple scopes)
const LANGUAGE_FLAGS_GLOBAL = {
    "German Dub": "https://aniworld.to/public/img/german.svg",
    "Deutsch": "https://aniworld.to/public/img/german.svg",
    "English Sub": "https://aniworld.to/public/img/japanese-english.svg",
    "German Sub": "https://aniworld.to/public/img/japanese-german.svg",
    "English Dub": "https://upload.wikimedia.org/wikipedia/commons/0/0b/English_language.svg",
    "English": "https://upload.wikimedia.org/wikipedia/commons/0/0b/English_language.svg",
};

document.addEventListener('DOMContentLoaded', function() {
    console.log('AnyLoader Web Interface loaded');

    // Get UI elements
    const versionDisplay = document.getElementById('version-display');
    const navTitle = document.getElementById('nav-title');
    const searchInput = document.getElementById('search-input');
    const searchBtn = document.getElementById('search-btn');
    const resultsSection = document.getElementById('results-section');
    const resultsContainer = document.getElementById('results-container');
    const loadingSection = document.getElementById('loading-section');
    const emptyState = document.getElementById('empty-state');
    const homeContent = document.getElementById('home-content');
    const localFiles = document.getElementById('local-files');
    const subscriptionsPanel = document.getElementById('subscriptions-panel');
    const popularNewSections = document.getElementById('popular-new-sections');
    const popularAnimeGrid = document.getElementById('popular-anime-grid');
    const newAnimeGrid = document.getElementById('new-anime-grid');

    // S.to and Movie4k grid elements
    const popularStoGrid = document.getElementById('popular-sto-grid');
    const newStoGrid = document.getElementById('new-sto-grid');
    const popularMovie4kGrid = document.getElementById('popular-movie4k-grid');
    const newMovie4kGrid = document.getElementById('new-movie4k-grid');
    // Provider column loading elements
    const aniworldLoading = document.getElementById('aniworld-loading');
    const aniworldContent = document.getElementById('aniworld-content');
    const stoLoading = document.getElementById('sto-loading');
    const stoContent = document.getElementById('sto-content');
    const movie4kLoading = document.getElementById('movie4k-loading');
    const movie4kContent = document.getElementById('movie4k-content');

    // Theme toggle elements
    const themeToggle = document.getElementById('theme-toggle');
    const themeIcon = document.getElementById('theme-icon');

    // Download modal elements
    const downloadModal = document.getElementById('download-modal');
    const closeDownloadModal = document.getElementById('close-download-modal');
    const cancelDownload = document.getElementById('cancel-download');
    const confirmDownload = document.getElementById('confirm-download');
    const episodeTreeLoading = document.getElementById('episode-tree-loading');
    const episodeTree = document.getElementById('episode-tree');
    const selectedEpisodeCount = document.getElementById('selected-episode-count');
    const languageSelect = document.getElementById('language-select');

    // Queue modal elements
    const queueModal = document.getElementById('queue-modal');
    const queueModalEmpty = document.getElementById('queue-modal-empty');
    const closeQueueModalBtn = document.getElementById('close-queue-modal');
    const downloadQueueBtn = document.getElementById('download-queue-btn');
    const downloadBadge = document.getElementById('download-badge');
    const queuedDownloads = document.getElementById('queued-downloads');
    const activeDownloads = document.getElementById('active-downloads');
    const completedDownloads = document.getElementById('completed-downloads');
    const failedDownloads = document.getElementById('failed-downloads');
    const queuedQueueList = document.getElementById('queued-queue-list');
    const activeQueueList = document.getElementById('active-queue-list');
    const completedQueueList = document.getElementById('completed-queue-list');
    const failedQueueList = document.getElementById('failed-queue-list');

    // Current download data
    let currentDownloadData = null;
    let availableEpisodes = {};
    let availableMovies = [];
    let selectedEpisodes = new Set();
    let progressInterval = null;
    let selectionMode = null; // 'local' | 'online' | null
    let currentDescription = '';
    let modalWatchProgress = {}; // watch progress for episodes in download modal
    let progressPollInterval = null;
    let seriesLanguages = []; // available languages for current series in modal
    let modalAbortController = null; // AbortController for modal fetch cleanup

    const QUEUED_STATUSES = new Set(['pending', 'fetching_links', 'resolving', 'extracting', 'queued']);

    function splitQueueItems(items) {
        const queued = items.filter(item => QUEUED_STATUSES.has(item.status));
        const active = items.filter(item => item.status === 'downloading');
        return { queued, active };
    }

    // Description section elements
    const descriptionSection = document.getElementById('description-section');
    const descriptionToggle = document.getElementById('description-toggle');
    const descriptionContent = document.getElementById('description-content');
    const descriptionText = document.getElementById('description-text');
    const episodeSelection = document.getElementById('episode-selection');

    // Language flag image mapping (all sites)
    const LANGUAGE_FLAGS = {
        "German Dub": "https://aniworld.to/public/img/german.svg",
        "Deutsch": "https://aniworld.to/public/img/german.svg",
        "English Sub": "https://aniworld.to/public/img/japanese-english.svg",
        "German Sub": "https://aniworld.to/public/img/japanese-german.svg",
        "English Dub": "https://upload.wikimedia.org/wikipedia/commons/0/0b/English_language.svg",
        "English": "https://upload.wikimedia.org/wikipedia/commons/0/0b/English_language.svg",
    };

    // Short abbreviations for per-episode language indicators
    const LANGUAGE_ABBR = {
        "German Dub": "GD", "Deutsch": "DE", "German Sub": "GS",
        "English Sub": "ES", "English Dub": "ED", "English": "EN",
    };

    // Track which queue groups are expanded (persists across poll updates)
    let expandedGroups = new Set();
    let queueGroupsInitialized = false;

    // Saved user preferences (loaded from server)
    let userPreferences = {};

    // Load version info and providers on page load
    loadVersionInfo();

    // Load user preferences from server, then initialize UI
    loadUserPreferences();

    // Check for active downloads on page load
    checkQueueStatus();
    loadAvailableProviders();

    // Queue modal open/close
    if (downloadQueueBtn) {
        downloadQueueBtn.addEventListener('click', () => {
            queueModal.style.display = 'flex';
        });
    }
    if (closeQueueModalBtn) {
        closeQueueModalBtn.addEventListener('click', () => {
            queueModal.style.display = 'none';
        });
    }
    if (queueModal) {
        queueModal.addEventListener('click', (e) => {
            if (e.target === queueModal) queueModal.style.display = 'none';
        });
    }

    // Load popular and new anime on page load
    loadPopularAndNewAnime();

    // Load "Continue Watching" section (defined in IIFE, exported to window)
    if (window.loadContinueWatching) window.loadContinueWatching();

    // Load media library stats
    fetch('/api/media-stats')
        .then(r => {
            if (!r.ok) throw new Error(`HTTP ${r.status}`);\n            return r.json();
        })
        .then(stats => {
            if (!stats || !stats.episodes) return;
            const box = document.getElementById('media-stats-box');
            const items = document.getElementById('media-stats-items');
            if (!box || !items) return;
            const rows = [
                ['Series', stats.series],
                ['Seasons', stats.seasons],
                ['Episodes', stats.episodes],
                ['Size', stats.size],
            ];
            items.innerHTML = rows.map(([label, val]) =>
                `<div class="media-stat-row">
                    <span class="media-stat-label">${label}</span>
                    <span class="media-stat-value">${val}</span>
                </div>`
            ).join('');
            box.style.display = 'block';
        })
        .catch(() => {});

    // Initialize theme (default is dark mode)
    initializeTheme();

    // Initialize accent color from saved preferences
    initializeAccentColor();

    // Search functionality
    if (searchBtn) {
        searchBtn.addEventListener('click', performSearch);
    }
    if (searchInput) {
        searchInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                performSearch();
            }
        });
    }

    // Filter dropdown toggle
    const filterBtn = document.getElementById('filter-btn');
    const filterDropdown = document.getElementById('nav-search-filters');
    if (filterBtn && filterDropdown) {
        filterBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            const open = filterDropdown.classList.toggle('open');
            filterBtn.classList.toggle('open', open);
        });
        document.addEventListener('click', function(e) {
            if (!filterBtn.contains(e.target) && !filterDropdown.contains(e.target)) {
                filterDropdown.classList.remove('open');
                filterBtn.classList.remove('open');
            }
        });
    }

    // Download modal functionality
    if (closeDownloadModal) {
        closeDownloadModal.addEventListener('click', hideDownloadModal);
    }
    if (cancelDownload) {
        cancelDownload.addEventListener('click', hideDownloadModal);
    }
    if (confirmDownload) {
        confirmDownload.addEventListener('click', startDownload);
    }
    // Theme toggle functionality (only if element exists)
    if (themeToggle) {
        themeToggle.addEventListener('click', toggleTheme);
    }

    // Update modal close handlers
    const updateModal = document.getElementById('update-modal');
    const closeUpdateModal = document.getElementById('close-update-modal');
    const closeUpdateModalBtn = document.getElementById('close-update-modal-btn');
    const _hideUpdateModal = () => { if (updateModal) updateModal.style.display = 'none'; };
    if (closeUpdateModal) closeUpdateModal.addEventListener('click', _hideUpdateModal);
    if (closeUpdateModalBtn) closeUpdateModalBtn.addEventListener('click', _hideUpdateModal);
    if (updateModal) updateModal.addEventListener('click', e => { if (e.target === updateModal) _hideUpdateModal(); });

    // Provider refresh buttons
    const refreshAniworldBtn = document.getElementById('refresh-aniworld');
    const refreshStoBtn = document.getElementById('refresh-sto');
    const refreshMovie4kBtn = document.getElementById('refresh-movie4k');
    if (refreshAniworldBtn) refreshAniworldBtn.addEventListener('click', () => loadProviderAniworld(true));
    if (refreshStoBtn) refreshStoBtn.addEventListener('click', () => loadProviderSto(true));
    if (refreshMovie4kBtn) refreshMovie4kBtn.addEventListener('click', () => loadProviderMovie4k(true));

    // Navbar title click → full page reload
    if (navTitle) {
        navTitle.addEventListener('click', function() {
            location.reload();
        });
    }

    // Close modal when clicking outside
    if (downloadModal) {
        downloadModal.addEventListener('click', function(e) {
            if (e.target === downloadModal) {
                hideDownloadModal();
            }
        });
    }

    function loadVersionInfo() {
        fetch('/api/info')
            .then(response => {
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                return response.json();
            })
            .then(data => {
                if (versionDisplay) versionDisplay.textContent = `v${data.version}`;
                if (!data.is_newest && data.latest_version) {
                    const curEl = document.getElementById('update-current-version');
                    const newEl = document.getElementById('update-latest-version');
                    if (curEl) curEl.textContent = `v${data.version}`;
                    if (newEl) newEl.textContent = `v${data.latest_version}`;
                    if (updateModal) updateModal.style.display = 'flex';
                }
            })
            .catch(error => {
                console.error('Failed to load version info:', error);
                if (versionDisplay) versionDisplay.textContent = 'v?.?.?';
            });
    }

    function loadUserPreferences() {
        fetch('/api/preferences')
            .then(response => {
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                return response.json();
            })
            .then(data => {
                if (data.success && data.preferences) {
                    userPreferences = data.preferences;
                    console.log('Loaded user preferences:', userPreferences);

                    // Sync accent color from server to localStorage
                    if (userPreferences.accent_color) {
                        localStorage.setItem('accentColor', userPreferences.accent_color);
                        applyAccentColor(userPreferences.accent_color);
                    }
                }
            })
            .catch(error => {
                console.error('Failed to load user preferences:', error);
            });
    }

    function loadAvailableProviders() {
        // Provider is now auto-detected on backend - no UI needed
    }

    // ── site filter checkboxes ────────────────────────────────────────────────

    const SITE_LABELS = {
        'aniworld.to':       'Anime',
        's.to':              'Serien',
        'movie4k.sx':        'Movies',
        'filmpalast.to':     'Filmpalast',
        'kinoger.com':       'Kinoger',
        'megakino4.org':     'MegaKino',
        'moflix-stream.xyz': 'Moflix',
    };
    const SITE_FILTER_KEY = 'selectedSiteFilters';

    function initSiteFilters() {
        const container = document.getElementById('nav-search-filters');
        if (!container) return;

        fetch('/api/providers')
            .then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);\n                return r.json();
            })
            .then(data => {
                const providers = (data.providers || []);
                const saved = _loadSavedSites(providers);

                container.innerHTML = '';
                providers.forEach(name => {
                    const label = document.createElement('label');
                    label.className = 'site-option';

                    const cb = document.createElement('input');
                    cb.type = 'checkbox';
                    cb.name = 'site';
                    cb.value = name;
                    cb.id = 'site-' + name.replace(/[^a-z0-9]/gi, '-');
                    cb.checked = saved.includes(name);
                    cb.addEventListener('change', _saveSiteSelection);

                    const span = document.createElement('span');
                    span.className = 'checkbox-label';
                    span.textContent = SITE_LABELS[name] || name.split('.')[0];

                    label.appendChild(cb);
                    label.appendChild(span);
                    container.appendChild(label);
                });
            })
            .catch(() => {});
    }

    function _loadSavedSites(available) {
        try {
            const raw = localStorage.getItem(SITE_FILTER_KEY);
            if (raw) {
                const parsed = JSON.parse(raw);
                if (Array.isArray(parsed) && parsed.length > 0) {
                    return parsed.filter(s => available.includes(s));
                }
            }
        } catch (_) {}
        return available.slice(); // default: all checked
    }

    function _saveSiteSelection() {
        const checked = Array.from(
            document.querySelectorAll('input[name="site"]:checked')
        ).map(cb => cb.value);
        try { localStorage.setItem(SITE_FILTER_KEY, JSON.stringify(checked)); } catch (_) {}
    }

    initSiteFilters();

    function populateLanguageDropdown(site, languages) {
        if (!languageSelect) {
            console.error('Language select element not found!');
            return;
        }
        // Safely access languageSelect querySelectorAll (defensive programming)
        if (typeof languageSelect.querySelectorAll !== 'function') {
            console.error('Language select element is not a valid DOM element!');
            return;
        }

        languageSelect.innerHTML = '';

        // Use dynamic languages if available, otherwise fall back to site defaults
        let availableLanguages = languages || [];
        let defaultLanguage = '';
        if (availableLanguages.length === 0) {
            if (site === 'movie4k.sx') {
                availableLanguages = ['Deutsch', 'English'];
                defaultLanguage = 'Deutsch';
            } else if (site === 's.to') {
                availableLanguages = ['German Dub', 'English Dub'];
                defaultLanguage = 'German Dub';
            } else {
                availableLanguages = ['German Dub', 'English Sub', 'German Sub'];
                defaultLanguage = 'German Sub';
            }
        } else {
            if (site === 'movie4k.sx') {
                defaultLanguage = 'Deutsch';
            } else if (site === 's.to') {
                defaultLanguage = 'German Dub';
            } else {
                defaultLanguage = 'German Sub';
            }
        }

        // Determine which language to select
        let selectedLang = userPreferences.default_language || '';
        if (!selectedLang || !availableLanguages.includes(selectedLang)) {
            selectedLang = defaultLanguage && availableLanguages.includes(defaultLanguage) ? defaultLanguage : availableLanguages[0] || '';
        }

        // Create flag image buttons instead of dropdown options
        availableLanguages.forEach(lang => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'language-btn' + (lang === selectedLang ? ' active' : '');
            btn.dataset.language = lang;
            btn.title = lang;
            const flagUrl = LANGUAGE_FLAGS[lang] || '';
            if (flagUrl) {
                btn.innerHTML = `<img src="${flagUrl}" alt="${lang}" height="30">`;
            } else {
                btn.textContent = lang;
            }
            btn.addEventListener('click', () => {
                languageSelect.querySelectorAll('.language-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            });
            languageSelect.appendChild(btn);
        });
    }

    function getSelectedLanguage() {
        const activeBtn = languageSelect ? languageSelect.querySelector('.language-btn.active') : null;
        return activeBtn ? activeBtn.dataset.language : '';
    }

    function isDirectUrl(input) {
        return input.startsWith('http://') || input.startsWith('https://');
    }

    function getSelectedSites() {
        const checked = document.querySelectorAll('input[name="site"]:checked');
        return Array.from(checked).map(cb => cb.value);
    }

    function performSearch() {
        const query = searchInput.value.trim();
        if (!query) {
            showHomeContent();
            return;
        }

        // Show loading state
        showLoadingState();
        searchBtn.disabled = true;
        searchBtn.textContent = 'Searching...';

        // Detect if input is a direct URL
        if (isDirectUrl(query)) {
            fetch('/api/direct', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: query })
            })
            .then(response => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
                }
                return response.json();
            })
            })
            .then(data => {
                if (!data) return;
                if (data.success) {
                    displaySearchResults([data.result]);
                } else {
                    showNotification(data.error || 'Failed to load URL', 'error');
                    showEmptyState();
                }
            })
            .catch(error => {
                console.error('Direct URL error:', error);
                showNotification('Failed to load URL. Please check and try again.', 'error');
                showEmptyState();
            })
            .finally(() => {
                searchBtn.disabled = false;
                searchBtn.textContent = 'Search';
                hideLoadingState();
            });
            return;
        }

        // Normal search with selected site checkboxes
        const selectedSites = getSelectedSites();
        if (selectedSites.length === 0) {
            showNotification('Please select at least one site to search', 'error');
            searchBtn.disabled = false;
            searchBtn.textContent = 'Search';
            hideLoadingState();
            return;
        }

        fetch('/api/search', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: query, sites: selectedSites })
        })
        .then(response => {
            if (response.status === 401) { window.location.href = '/login'; return; }
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            return response.json();
        })
        .then(data => {
            if (!data) return;
            if (data.success) {
                displaySearchResults(data.results);
                if ((!data.results || data.results.length === 0) && selectedSites.includes('s.to')) {
                    showNotification('No results. If s.to was unreachable, a Cloudflare challenge may be blocking it — open s.to in your browser to solve it, then retry.', 'warning');
                }
            } else {
                const stoHint = selectedSites.includes('s.to')
                    ? ' s.to may be blocked by a Cloudflare challenge.'
                    : '';
                showNotification((data.error || 'Search failed') + stoHint, 'error');
                showEmptyState();
            }
        })
        .catch(error => {
            console.error('Search error:', error);
            const stoHint = selectedSites.includes('s.to')
                ? ' If s.to was involved, a Cloudflare challenge may be the cause.'
                : '';
            showNotification('Search failed. Please try again.' + stoHint, 'error');
            showEmptyState();
        })
        .finally(() => {
            searchBtn.disabled = false;
            searchBtn.textContent = 'Search';
            hideLoadingState();
        });
    }

    function displaySearchResults(results) {
        if (!results || results.length === 0) {
            showEmptyState();
            return;
        }

        resultsContainer.innerHTML = '';

        results.forEach(anime => {
            const animeCard = createAnimeCard(anime);
            resultsContainer.appendChild(animeCard);
        });

        showResultsSection();
    }

    function abbreviateSite(site) {
        if (!site) return '';
        const map = {
            'aniworld.to':       'AniWorld',
            's.to':              'S.to',
            'kinoger.com':       'Kinoger',
            'megakino4.org':     'MegaKino',
            'moflix-stream.xyz': 'Moflix',
            'movie4k.sx':        'Movie4K',
            'filmpalast.to':     'Filmpalast',
        };
        return map[site] || site.split('.')[0].replace(/-/g, '').slice(0, 10);
    }

    function createAnimeCard(anime) {
        const card = document.createElement('div');
        card.className = 'anime-card';

        // Handle cover image
        let coverStyle = '';
        if (anime.cover) {
            let coverUrl = anime.cover;
            // Make URL absolute if it's relative
            if (!coverUrl.startsWith('http')) {
                if (coverUrl.startsWith('//')) {
                    coverUrl = 'https:' + coverUrl;
                } else if (coverUrl.startsWith('/')) {
                    // Determine base URL based on site
                    let baseUrl = 'https://aniworld.to';
                    if (anime.site === 's.to') baseUrl = 'https://s.to';
                    else if (anime.site === 'movie4k.sx') baseUrl = 'https://movie4k.sx';
                    coverUrl = baseUrl + coverUrl;
                } else {
                    let baseUrl = 'https://aniworld.to';
                    if (anime.site === 's.to') baseUrl = 'https://s.to';
                    else if (anime.site === 'movie4k.sx') baseUrl = 'https://movie4k.sx';
                    coverUrl = baseUrl + '/' + coverUrl;
                }
            }

            // Upgrade image resolution from 150x225 to 220x330 for better quality
            coverUrl = coverUrl.replace("150x225", "220x330");

            coverStyle = `style="background-image: url('${coverUrl}')"`;
        }

        // Build source hints
        const sources = (anime.sources && anime.sources.length > 0)
            ? anime.sources
            : [{ site: anime.site, url: anime.url }];
        const sourceCount = sources.length;

        // Top-right badge: number of sources (only when more than one)
        const countBadgeHtml = sourceCount > 1
            ? `<div class="card-source-count">${sourceCount} Sites</div>`
            : '';

        // Bottom pills: one chip per site
        const pillsHtml = sources
            .map(s => `<span class="card-source-badge">${escapeHtml(abbreviateSite(s.site))}</span>`)
            .join('');
        const badgesHtml = pillsHtml
            ? `<div class="card-source-badges">${pillsHtml}</div>`
            : '';

        card.innerHTML = `
            ${countBadgeHtml}
            <div class="anime-card-background" ${coverStyle}></div>
            <div class="anime-card-content">
                <div class="anime-title">${escapeHtml(anime.title)}</div>
                ${badgesHtml}
            </div>
        `;

        // Make the entire card clickable to open download modal
        const episodeLabel = (anime.type === 'movie' || anime.is_movie) ? 'Movie' : 'Series';
        card.addEventListener('click', () => {
            showDownloadModal(anime.title, episodeLabel, anime.url, anime.cover, undefined, anime.sources);
        });

        return card;
    }

    function showDownloadModal(animeTitle, episodeTitle, episodeUrl, coverUrl, folderPath, sources) {
        // Detect site from URL
        let detectedSite = 'aniworld.to'; // default
        const url = episodeUrl || '';
        if (url.includes('movie4k')) {
            detectedSite = 'movie4k.sx';
        } else if (url.includes('filmpalast')) {
            detectedSite = 'filmpalast.to';
        } else if (url.includes('/serie/') || url.includes('s.to')) {
            detectedSite = 's.to';
        }

        const MOVIE_SITES = ['movie4k.sx', 'filmpalast.to', 'kinoger.com', 'megakino4.org', 'moflix-stream.xyz'];
        const isMovieSite = MOVIE_SITES.includes(detectedSite);

        // Apply simplified movie-mode layout immediately (hides episode tree via CSS)
        downloadModal.classList.toggle('movie-mode', isMovieSite);

        currentDownloadData = {
            anime: animeTitle,
            episode: episodeTitle,
            url: episodeUrl,
            site: detectedSite,
            cover: coverUrl || '',
            folderPath: folderPath || '',
            sources: sources || [],
            downloadPath: '/Downloads'
        };

        // Reset selection state
        selectedEpisodes.clear();
        selectionMode = null;
        availableEpisodes = {};
        availableMovies = [];
        currentDescription = '';

        // Populate modal
        const titleEl = document.getElementById('download-anime-title');
        titleEl.textContent = animeTitle;
        // Show a type badge next to the title
        let typeBadge = titleEl.parentNode.querySelector('.modal-type-badge');
        if (!typeBadge) {
            typeBadge = document.createElement('span');
            typeBadge.className = 'modal-type-badge';
            titleEl.after(typeBadge);
        }
        typeBadge.textContent = isMovieSite ? 'Movie' : 'Series';
        typeBadge.dataset.type = isMovieSite ? 'movie' : 'series';

        // Show cover when available
        const coverContainer = document.getElementById('download-cover');
        const coverImg = document.getElementById('download-cover-img');
        if (coverContainer && coverImg) {
            if (!coverUrl) {
                coverContainer.style.display = 'none';
            } else {
                // Normalize relative / protocol-relative cover URLs (same as home cards)
                let resolved = coverUrl;
                if (!resolved.startsWith('data:') && !resolved.startsWith('http')) {
                    if (resolved.startsWith('//')) {
                        resolved = 'https:' + resolved;
                    } else if (resolved.startsWith('/')) {
                        const siteBase = { 'aniworld.to': 'https://aniworld.to', 's.to': 'https://s.to', 'movie4k.sx': 'https://movie4k.sx' };
                        const site = currentDownloadData.site || detectedSite;
                        resolved = (siteBase[site] || 'https://aniworld.to') + resolved;
                    }
                }
                coverImg.src = resolved;
                coverImg.alt = animeTitle || 'Cover';
                coverContainer.style.display = 'block';
            }
        }

        // Reset language buttons
        if (languageSelect) {
            languageSelect.innerHTML = '';
        }

        // Reset description section
        if (descriptionSection) descriptionSection.style.display = 'none';
        if (descriptionContent) descriptionContent.style.display = 'none';
        if (descriptionToggle) {
            descriptionToggle.classList.remove('expanded');
            const icon = descriptionToggle.querySelector('i');
            if (icon) icon.className = 'fas fa-chevron-down';
        }

        // For movies the episode section is hidden by .movie-mode CSS; for series reset it
        if (!isMovieSite && episodeSelection) episodeSelection.style.display = '';

        // Reset movie-specific footer buttons
        const moviePlayBtn = document.getElementById('movie-play-btn');
        const movieCastBtn = document.getElementById('movie-cast-btn');
        if (moviePlayBtn) moviePlayBtn.style.display = 'none';
        if (movieCastBtn) movieCastBtn.style.display = 'none';

        // Reset action button
        confirmDownload.textContent = 'Start Download';
        confirmDownload.className = 'primary-btn';
        confirmDownload.disabled = true;

        // Show loading state for episodes (hidden for movies — no tree needed)
        episodeTreeLoading.style.display = isMovieSite ? 'none' : 'flex';
        episodeTree.style.display = 'none';
        updateSelectedCount();

        // Fetch download path from backend
        fetch('/api/download-path')
            .then(response => {
                if (!response.ok) throw new Error(`HTTP ${response.status}`);\n                return response.json();
            })
            .then(data => {
                currentDownloadData.downloadPath = data.path;
                const pathEl = document.getElementById('download-path');
                if (pathEl) pathEl.textContent = data.path;
            })
            .catch(error => {
                console.error('Failed to fetch download path:', error);
            });

        // Build request body
        const reqBody = { series_url: episodeUrl };
        if (folderPath) {
            reqBody.folder_path = folderPath;
        }
        if (sources && sources.length > 1) {
            reqBody.sources = sources;
        }

        // Create new AbortController for this modal session
        if (modalAbortController) modalAbortController.abort();
        modalAbortController = new AbortController();

        // Fetch episodes and watch progress in parallel
        Promise.all([
            fetch('/api/episodes', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(reqBody),
                signal: modalAbortController.signal
            }).then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.json();
            }),
            fetch('/api/watch-progress', { signal: modalAbortController.signal })
                .then(r => {
                    if (!r.ok) throw new Error(`HTTP ${r.status}`);
                    return r.json();
                })
                .catch((err) => {
                    if (err.name === 'AbortError') throw err;
                    console.error('watch-progress error:', err);
                    return { success: false };
                })
        ])
        .then(([data, progressData]) => {
            // Validate response structures before using them
            const progressSuccess = progressData && typeof progressData === 'object' && progressData.success === true;
            const hasValidProgress = progressSuccess && typeof progressData.progress === 'object';
            modalWatchProgress = hasValidProgress ? progressData.progress : {};
            if (data && data.success) {
                availableEpisodes = data.episodes;
                availableMovies = data.movies || [];
                currentDescription = data.description || '';
                seriesLanguages = data.available_languages || [];
                renderEpisodeTree();

                // Start polling watch progress while modal is open
                if (progressPollInterval) clearInterval(progressPollInterval);
                progressPollInterval = setInterval(refreshModalProgress, 10000);

                // Populate language buttons
                populateLanguageDropdown(
                    currentDownloadData.site,
                    seriesLanguages
                );

                // Populate subscription language buttons (if panel is open)
                if (window.populateSubLanguageButtons) window.populateSubLanguageButtons(seriesLanguages);

                // Show description
                if (currentDescription && descriptionSection && descriptionText) {
                    descriptionText.textContent = currentDescription;
                    descriptionSection.style.display = 'block';
                }

                // For single movies: hide episode tree, expand description, auto-select, show footer actions
                const isSingleMovie = Object.keys(availableEpisodes).length === 0
                    && availableMovies && availableMovies.length <= 1;
                if (isSingleMovie) {
                    if (episodeSelection) episodeSelection.style.display = 'none';
                    if (currentDescription) {
                        if (descriptionContent) descriptionContent.style.display = 'block';
                        if (descriptionToggle) {
                            descriptionToggle.classList.add('expanded');
                            const icon = descriptionToggle.querySelector('i');
                            if (icon) icon.className = 'fas fa-chevron-up';
                        }
                    }
                    // Auto-select the single movie
                    if (availableMovies.length === 1) {
                        toggleMovie(availableMovies[0], true);

                        // If movie is already downloaded, show Play/Cast in footer
                        const singleMovie = availableMovies[0];
                        if (singleMovie.local && singleMovie.local_path) {
                            const moviePlayBtn = document.getElementById('movie-play-btn');
                            const movieCastBtn = document.getElementById('movie-cast-btn');
                            if (moviePlayBtn) {
                                const mvProg = modalWatchProgress[singleMovie.local_path] || null;
                                const mvPct = mvProg ? (mvProg.percentage || 0) : 0;
                                moviePlayBtn.style.display = 'inline-flex';
                                if (mvPct > 95) {
                                    moviePlayBtn.innerHTML = '<i class="fas fa-play"></i> Replay';
                                    moviePlayBtn.title = 'Replay';
                                } else if (mvPct > 5) {
                                    moviePlayBtn.innerHTML = `<i class="fas fa-redo"></i> Resume (${Math.round(mvPct)}%)`;
                                    moviePlayBtn.title = `Resume from ${Math.round(mvPct)}%`;
                                } else {
                                    moviePlayBtn.innerHTML = '<i class="fas fa-play"></i> Play';
                                    moviePlayBtn.title = 'Play';
                                }
                                moviePlayBtn.onclick = () => {
                                    const liveProg = modalWatchProgress[singleMovie.local_path] || null;
                                    const livePct = liveProg ? (liveProg.percentage || 0) : 0;
                                    const startTime = (livePct > 5 && livePct < 95 && liveProg) ? liveProg.current_time : 0;
                                    window.streamFile({ path: singleMovie.local_path, name: singleMovie.title }, startTime);
                                };
                            }
                            if (movieCastBtn) {
                                movieCastBtn.style.display = 'inline-flex';
                                movieCastBtn.onclick = () => openCastModalForFile({ path: singleMovie.local_path, name: singleMovie.title });
                            }
                        }
                    }
                }
            } else {
                const errMsg = data.error || 'Failed to load episodes';
                showNotification(errMsg, 'error');
                episodeTree.innerHTML = `<div class="episode-empty-state"><i class="fas fa-exclamation-circle"></i><p>${escapeHtml(errMsg)}</p></div>`;
                populateLanguageDropdown(currentDownloadData.site);
            }
        })
        .catch(error => {
            console.error('Failed to fetch episodes:', error);
            showNotification('Failed to load episodes', 'error');
            episodeTree.innerHTML = '<div class="episode-empty-state"><i class="fas fa-exclamation-circle"></i><p>Failed to load episodes. Check your connection.</p></div>';
            populateLanguageDropdown(currentDownloadData.site);
        })
        .finally(() => {
            episodeTreeLoading.style.display = 'none';
            episodeTree.style.display = 'block';
        });

        // Setup description toggle handler (remove old listeners by replacing)
        const currentToggle = document.getElementById('description-toggle');
        if (currentToggle && currentToggle.parentNode) {
            const newToggle = currentToggle.cloneNode(true);
            currentToggle.parentNode.replaceChild(newToggle, currentToggle);
            newToggle.addEventListener('click', () => {
                const content = document.getElementById('description-content');
                if (!content) return;
                const isVisible = content.style.display !== 'none';
                content.style.display = isVisible ? 'none' : 'block';
                newToggle.classList.toggle('expanded', !isVisible);
                const icon = newToggle.querySelector('i');
                if (icon) icon.className = isVisible ? 'fas fa-chevron-down' : 'fas fa-chevron-up';
            });
        }

        downloadModal.style.display = 'flex';

        // Show subscribe button for series (not for single movies), and check subscription status
        const subscribeBtn = document.getElementById('subscribe-btn');
        const subscriptionOptions = document.getElementById('subscription-options');
        const isMovie = isMovieSite;

        if (subscribeBtn && !isMovie && currentDownloadData.url) {
            subscribeBtn.style.display = 'inline-flex';
            subscribeBtn.classList.remove('is-subscribed');
            subscribeBtn.innerHTML = '<i class="fas fa-star"></i> Subscribe';
            if (subscriptionOptions) subscriptionOptions.style.display = 'none';

            // Check if already subscribed
            fetch('/api/subscriptions/check-url', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ series_url: episodeUrl })
            })
            .then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.json();
            })
            .then(d => {
                if (d && d.success && d.subscribed && d.subscription && typeof d.subscription === 'object') {
                    subscribeBtn.classList.add('is-subscribed');
                    subscribeBtn.innerHTML = '<i class="fas fa-star"></i> Subscribed';
                    // Pre-fill options from existing sub (with safe property access)
                    const notifyCheck = document.getElementById('sub-opt-notify');
                    const autoCheck = document.getElementById('sub-opt-auto-download');
                    if (notifyCheck && d.subscription.notify !== undefined) notifyCheck.checked = !!d.subscription.notify;
                    if (autoCheck && d.subscription.auto_download !== undefined) autoCheck.checked = !!d.subscription.auto_download;
                }
            })
            .catch(() => {});
        } else if (subscribeBtn) {
            subscribeBtn.style.display = 'none';
            if (subscriptionOptions) subscriptionOptions.style.display = 'none';
        }
    }

    // Subscribe button toggle logic
    const subscribeBtn = document.getElementById('subscribe-btn');
    const subOptNotify = document.getElementById('sub-opt-notify');
    const subOptAutoDownload = document.getElementById('sub-opt-auto-download');
    const subConfirmBtn = document.getElementById('sub-confirm-btn');
    const subUnsubscribeBtn = document.getElementById('sub-unsubscribe-btn');
    const subCancelBtn = document.getElementById('sub-cancel-btn');
    const subscriptionOptionsPanel = document.getElementById('subscription-options');

    if (subscribeBtn) {
        subscribeBtn.addEventListener('click', () => {
            if (!subscriptionOptionsPanel) return;
            const isVisible = subscriptionOptionsPanel.style.display !== 'none';
            subscriptionOptionsPanel.style.display = isVisible ? 'none' : 'block';
            // Show/hide unsubscribe button based on subscription status
            if (subUnsubscribeBtn) {
                subUnsubscribeBtn.style.display = subscribeBtn.classList.contains('is-subscribed') ? 'inline-flex' : 'none';
            }
            if (!isVisible) {
                if (window.populateSubLanguageButtons) window.populateSubLanguageButtons(seriesLanguages);
                // Show lang section only if auto-download is checked
                const subLangSection = document.getElementById('sub-lang-section');
                if (subLangSection && subOptAutoDownload) {
                    subLangSection.style.display = subOptAutoDownload.checked ? 'flex' : 'none';
                }
            }
        });
    }

    // Toggle sub-language section when auto-download checkbox changes
    if (subOptAutoDownload) {
        subOptAutoDownload.addEventListener('change', () => {
            const subLangSection = document.getElementById('sub-lang-section');
            if (subLangSection) subLangSection.style.display = subOptAutoDownload.checked ? 'flex' : 'none';
        });
    }

    if (subCancelBtn) {
        subCancelBtn.addEventListener('click', () => {
            if (subscriptionOptionsPanel) subscriptionOptionsPanel.style.display = 'none';
        });
    }

    if (subConfirmBtn) {
        subConfirmBtn.addEventListener('click', () => {
            if (!currentDownloadData) return;
            const notify = subOptNotify ? subOptNotify.checked : true;
            const autoDownload = subOptAutoDownload ? subOptAutoDownload.checked : false;
            const subLang = (window.getSubSelectedLanguage ? window.getSubSelectedLanguage() : '') || getSelectedLanguage() || currentDownloadData.language || '';
            const isCurrentlySubscribed = subscribeBtn && subscribeBtn.classList.contains('is-subscribed');

            if (isCurrentlySubscribed) {
                // Update existing subscription
                fetch('/api/subscriptions/check-url', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ series_url: currentDownloadData.url })
                })
                .then(r => r.json())
                .then(d => {
                    if (d.success && d.subscription) {
                        return fetch(`/api/subscriptions/${d.subscription.id}`, {
                            method: 'PUT',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ notify, auto_download: autoDownload, language: subLang })
                        });
                    }
                })
                .then(r => r ? r.json() : null)
                .then(d => {
                    if (d && d.success) {
                        showNotification('Subscription updated', 'success');
                        if (subscriptionOptionsPanel) subscriptionOptionsPanel.style.display = 'none';
                    }
                })
                .catch(() => showNotification('Failed to update subscription', 'error'));
            } else {
                // New subscription
                const coverUrl = currentDownloadData.cover || '';
                fetch('/api/subscriptions', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        series_url: currentDownloadData.url,
                        title: currentDownloadData.anime,
                        cover: coverUrl,
                        site: currentDownloadData.site,
                        language: subLang,
                        notify,
                        auto_download: autoDownload
                    })
                })
                .then(r => {
                    if (!r.ok) throw new Error(`HTTP ${r.status}`);
                    return r.json();
                })
                .then(d => {
                    if (d && typeof d === 'object' && d.success) {
                        showNotification(`Subscribed to ${currentDownloadData.anime}`, 'success');
                        if (subscribeBtn) {
                            subscribeBtn.classList.add('is-subscribed');
                            subscribeBtn.innerHTML = '<i class="fas fa-star"></i> Subscribed';
                        }
                        if (subscriptionOptionsPanel) subscriptionOptionsPanel.style.display = 'none';
                    } else {
                        showNotification((d && d.error) || 'Failed to subscribe', 'error');
                    }
                })
                .catch(() => showNotification('Failed to subscribe', 'error'));
            }
        });
    }

    if (subUnsubscribeBtn) {
        subUnsubscribeBtn.addEventListener('click', () => {
            if (!currentDownloadData) return;
            fetch('/api/subscriptions/check-url', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ series_url: currentDownloadData.url })
            })
            .then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.json();
            })
            .then(d => {
                if (d && d.success && d.subscription && d.subscription.id) {
                    return fetch(`/api/subscriptions/${d.subscription.id}`, { method: 'DELETE' })
                        .then(r => {
                            if (!r.ok) throw new Error(`HTTP ${r.status}`);
                            return r.json();
                        });
                }
            })
            .then(d => {
                if (d && typeof d === 'object' && d.success) {
                    showNotification('Unsubscribed', 'success');
                    if (subscribeBtn) {
                        subscribeBtn.classList.remove('is-subscribed');
                        subscribeBtn.innerHTML = '<i class="fas fa-star"></i> Subscribe';
                    }
                    if (subscriptionOptionsPanel) subscriptionOptionsPanel.style.display = 'none';
                }
            })
            .catch(() => showNotification('Failed to unsubscribe', 'error'));
        });
    }

    function refreshModalProgress() {
        if (!downloadModal || downloadModal.style.display === 'none') return;
        // Abort if modal abort signal exists (modal was closed)
        if (modalAbortController && modalAbortController.signal.aborted) return;
        fetch('/api/watch-progress', { signal: modalAbortController?.signal })
            .then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.json();
            })
            .then(data => {
                if (!data || typeof data !== 'object' || !data.success) return;
                if (typeof data.progress !== 'object') return;
                modalWatchProgress = data.progress;
                episodeTree.querySelectorAll('tr[data-local-path]').forEach(tr => {
                    const localPath = tr.dataset.localPath;
                    const prog = modalWatchProgress[localPath] || null;
                    if (!prog) return; // No data for this path — preserve existing UI

                    const pct = prog.percentage || 0;
                    const titleCell = tr.querySelector('.episode-title-cell');
                    const playBtn = tr.querySelector('.episode-play-btn');
                    if (!titleCell || !playBtn) return;

                    // Update progress/watched badge in-place
                    titleCell.querySelectorAll('.ep-progress-inline, .ep-watched-badge').forEach(el => el.remove());
                    tr.classList.remove('episode-started', 'episode-watched');
                    if (pct > 95) {
                        titleCell.insertAdjacentHTML('beforeend', `<span class="ep-watched-badge" title="Watched"><i class="fas fa-check"></i></span>`);
                        tr.classList.add('episode-watched');
                        playBtn.className = 'episode-play-btn';
                        playBtn.title = 'Replay';
                        playBtn.innerHTML = '<i class="fas fa-play"></i>';
                    } else if (pct > 5) {
                        titleCell.insertAdjacentHTML('beforeend', `<span class="ep-progress-inline" title="${Math.round(pct)}% watched"><span class="ep-progress-bar"><span class="ep-progress-fill" style="width:${Math.round(pct)}%"></span></span></span>`);
                        tr.classList.add('episode-started');
                        playBtn.className = 'episode-play-btn episode-resume-btn';
                        playBtn.title = `Resume from ${Math.round(pct)}%`;
                        playBtn.innerHTML = '<i class="fas fa-redo"></i>';
                    } else {
                        playBtn.className = 'episode-play-btn';
                        playBtn.title = 'Play';
                        playBtn.innerHTML = '<i class="fas fa-play"></i>';
                    }
                });
            })
            .catch(() => {});
    }

    function hideDownloadModal() {
        downloadModal.style.display = 'none';
        // Abort ongoing fetch requests for this modal
        if (modalAbortController) {
            modalAbortController.abort();
            modalAbortController = null;
        }
        // Clear progress polling interval (single clearance point to prevent race condition)
        if (progressPollInterval) {
            clearInterval(progressPollInterval);
            progressPollInterval = null;
        }
        currentDownloadData = null;
        selectedEpisodes.clear();
        selectionMode = null;
        availableEpisodes = {};
        availableMovies = [];
        currentDescription = '';
        // Reset subscription options
        if (subscriptionOptionsPanel) subscriptionOptionsPanel.style.display = 'none';
        // Hide movie footer buttons
        const moviePlayBtn = document.getElementById('movie-play-btn');
        const movieCastBtn = document.getElementById('movie-cast-btn');
        if (moviePlayBtn) moviePlayBtn.style.display = 'none';
        if (movieCastBtn) movieCastBtn.style.display = 'none';
    }

    function renderEpisodeTree() {
        episodeTree.innerHTML = '';

        const seasonNums = Object.keys(availableEpisodes).sort((a, b) => Number(a) - Number(b));
        let activeSeason = seasonNums.length > 0 ? seasonNums[0] : null;

        // Season pills navigation
        if (seasonNums.length > 0 || (availableMovies && availableMovies.length > 0)) {
            const seasonNav = document.createElement('div');
            seasonNav.className = 'season-nav';
            seasonNav.id = 'season-nav';

            const seasonLabel = document.createElement('span');
            seasonLabel.className = 'season-nav-label';
            seasonLabel.textContent = 'Seasons:';
            seasonNav.appendChild(seasonLabel);

            seasonNums.forEach(seasonNum => {
                const pill = document.createElement('button');
                pill.className = 'season-pill' + (seasonNum === activeSeason ? ' active' : '');
                pill.textContent = seasonNum;
                pill.dataset.season = seasonNum;
                pill.addEventListener('click', () => {
                    seasonNav.querySelectorAll('.season-pill').forEach(p => p.classList.remove('active'));
                    pill.classList.add('active');
                    activeSeason = seasonNum;
                    renderSeasonTable(seasonNum);
                });
                seasonNav.appendChild(pill);
            });

            // Movies pill
            if (availableMovies && availableMovies.length > 0) {
                const moviePill = document.createElement('button');
                moviePill.className = 'season-pill';
                moviePill.textContent = 'Movies';
                moviePill.dataset.season = 'movies';
                moviePill.addEventListener('click', () => {
                    seasonNav.querySelectorAll('.season-pill').forEach(p => p.classList.remove('active'));
                    moviePill.classList.add('active');
                    activeSeason = 'movies';
                    renderMoviesTable();
                });
                seasonNav.appendChild(moviePill);
            }

            episodeTree.appendChild(seasonNav);

            // Quick-select action buttons
            const qsBar = document.createElement('div');
            qsBar.className = 'quick-select-bar';

            function makeQsBtn(text, onClick, extraClass) {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'qs-btn' + (extraClass ? ' ' + extraClass : '');
                btn.textContent = text;
                btn.addEventListener('click', onClick);
                return btn;
            }

            qsBar.appendChild(makeQsBtn('All', () => selectAllEpisodes()));
            qsBar.appendChild(makeQsBtn('Not in Library', () => selectNotInLibrary()));
            seasonNums.forEach(sNum => {
                qsBar.appendChild(makeQsBtn(`S${sNum}`, () => selectSeasonEpisodes(sNum)));
            });
            qsBar.appendChild(makeQsBtn('First 3', () => selectFirstN(3)));
            qsBar.appendChild(makeQsBtn('Clear', () => deselectAllEpisodes(), 'qs-btn-clear'));

            episodeTree.appendChild(qsBar);
        }

        // No episodes and no movies → show empty state
        if (seasonNums.length === 0 && (!availableMovies || availableMovies.length === 0)) {
            const emptyEl = document.createElement('div');
            emptyEl.className = 'episode-empty-state';
            emptyEl.innerHTML = '<i class="fas fa-exclamation-circle"></i><p>No episodes found for this series.<br><small>The site may be blocking requests (Cloudflare) or the URL is unsupported.</small></p>';
            episodeTree.appendChild(emptyEl);
            updateSelectedCount();
            return;
        }

        // Episode table container
        const tableContainer = document.createElement('div');
        tableContainer.className = 'episode-table-wrap';
        tableContainer.id = 'episode-table-container';
        episodeTree.appendChild(tableContainer);

        // Render first season or movies
        if (activeSeason) {
            renderSeasonTable(activeSeason);
        } else if (availableMovies && availableMovies.length > 0) {
            renderMoviesTable();
        }

        updateSelectedCount();

        function renderSeasonTable(seasonNum) {
            const container = document.getElementById('episode-table-container');
            const season = availableEpisodes[seasonNum];
            if (!season) return;

            container.innerHTML = `
                <table class="episode-table">
                    <thead>
                        <tr>
                            <th class="episode-checkbox-cell">
                                <input type="checkbox" id="season-${seasonNum}" title="Select all">
                            </th>
                            <th class="episode-number-cell">#</th>
                            <th>Title</th>
                            <th style="width:40px"></th>
                        </tr>
                    </thead>
                    <tbody></tbody>
                </table>
            `;

            const tbody = container.querySelector('tbody');
            const seasonCheckbox = container.querySelector(`#season-${seasonNum}`);

            season.forEach(episode => {
                const episodeId = `${episode.season}-${episode.episode}`;
                const isLocal = episode.local || false;
                const tr = document.createElement('tr');
                let stateClass = '';
                if (isLocal) {
                    const epProgress0 = (episode.local_path) ? (modalWatchProgress[episode.local_path] || null) : null;
                    const epPct0 = epProgress0 ? (epProgress0.percentage || 0) : 0;
                    if (epPct0 > 95) stateClass = ' episode-watched';
                    else if (epPct0 > 5) stateClass = ' episode-started';
                }
                tr.className = 'episode-row' + (isLocal ? ' local-episode' : '') + stateClass;
                if (isLocal && episode.local_path) tr.dataset.localPath = episode.local_path;

                // Watch progress for this episode (by local_path)
                const epProgress = (isLocal && episode.local_path) ? (modalWatchProgress[episode.local_path] || null) : null;
                const epPct = epProgress ? (epProgress.percentage || 0) : 0;

                let localBadge = '';
                let playBtn = '';
                let castBtn = '';
                let progressHtml = '';
                if (isLocal) {
                    localBadge = ' <span class="episode-local-badge"><i class="fas fa-check-circle"></i></span>';
                    castBtn = `<button class="episode-cast-btn" title="Cast"><i class="fas fa-tv"></i></button>`;
                    if (epPct > 95) {
                        playBtn = `<button class="episode-play-btn" title="Replay"><i class="fas fa-play"></i></button>`;
                        progressHtml = `<span class="ep-watched-badge" title="Watched"><i class="fas fa-check"></i></span>`;
                    } else if (epPct > 5) {
                        playBtn = `<button class="episode-play-btn episode-resume-btn" title="Resume from ${Math.round(epPct)}%"><i class="fas fa-redo"></i></button>`;
                        progressHtml = `<span class="ep-progress-inline" title="${Math.round(epPct)}% watched">
                            <span class="ep-progress-bar"><span class="ep-progress-fill" style="width:${Math.round(epPct)}%"></span></span>
                        </span>`;
                    } else {
                        playBtn = `<button class="episode-play-btn" title="Play"><i class="fas fa-play"></i></button>`;
                    }
                }

                // Per-episode language availability indicators (shown when episode differs from series)
                let langHtml = '';
                if (episode.languages && Array.isArray(episode.languages) && seriesLanguages.length > 0) {
                    const missing = seriesLanguages.filter(l => !episode.languages.includes(l));
                    const extra = episode.languages.filter(l => !seriesLanguages.includes(l));
                    if (missing.length > 0 || extra.length > 0) {
                        langHtml = '<span class="ep-lang-tags">';
                        seriesLanguages.forEach(lang => {
                            const has = episode.languages.includes(lang);
                            const flag = LANGUAGE_FLAGS[lang];
                            const abbr = LANGUAGE_ABBR[lang] || lang.slice(0, 2);
                            const title = has ? lang : `Missing: ${lang}`;
                            if (flag) {
                                langHtml += `<span class="ep-lang-tag ${has ? 'ep-lang-has' : 'ep-lang-missing'}" title="${title}"><img src="${flag}" height="12" alt="${abbr}"></span>`;
                            } else {
                                langHtml += `<span class="ep-lang-tag ${has ? 'ep-lang-has' : 'ep-lang-missing'}" title="${title}">${abbr}</span>`;
                            }
                        });
                        langHtml += '</span>';
                    }
                }

                tr.innerHTML = `
                    <td class="episode-checkbox-cell">
                        <input type="checkbox" class="episode-checkbox" id="episode-${episodeId}" data-local="${isLocal}" ${selectedEpisodes.has(episodeId) ? 'checked' : ''}>
                    </td>
                    <td class="episode-number-cell">${episode.episode}</td>
                    <td class="episode-title-cell">${formatEpisodeTitle(episode.title)}${localBadge}${progressHtml}${langHtml}</td>
                    <td class="episode-actions-cell">${castBtn}${playBtn}</td>
                `;

                const checkbox = tr.querySelector('.episode-checkbox');
                checkbox.addEventListener('change', () => {
                    if (!canSelectEpisode(isLocal, checkbox.checked)) {
                        checkbox.checked = false;
                        return;
                    }
                    toggleEpisode(episode, checkbox.checked);
                    updateHeaderCheckbox(seasonNum, seasonCheckbox);
                    updateCheckboxDimming();
                });

                tr.addEventListener('click', (e) => {
                    if (e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON' || e.target.closest('.episode-play-btn')) return;
                    if (!canSelectEpisode(isLocal, !checkbox.checked)) return;
                    checkbox.checked = !checkbox.checked;
                    toggleEpisode(episode, checkbox.checked);
                    updateHeaderCheckbox(seasonNum, seasonCheckbox);
                    updateCheckboxDimming();
                });

                // Play/resume and cast buttons for local episodes
                const playButton = tr.querySelector('.episode-play-btn');
                if (playButton && isLocal && episode.local_path) {
                    playButton.addEventListener('click', (e) => {
                        e.stopPropagation();
                        const liveProg = modalWatchProgress[episode.local_path] || null;
                        const livePct = liveProg ? (liveProg.percentage || 0) : 0;
                        const startTime = (livePct > 5 && livePct < 95 && liveProg) ? liveProg.current_time : 0;
                        window.streamFile({ path: episode.local_path, name: episode.title }, startTime);
                    });
                }
                const castButton = tr.querySelector('.episode-cast-btn');
                if (castButton && isLocal && episode.local_path) {
                    castButton.addEventListener('click', (e) => {
                        e.stopPropagation();
                        openCastModalForFile({ path: episode.local_path, name: episode.title });
                    });
                }

                tbody.appendChild(tr);
            });

            updateHeaderCheckbox(seasonNum, seasonCheckbox);
            seasonCheckbox.addEventListener('change', () => {
                const isChecked = seasonCheckbox.checked;
                season.forEach(episode => {
                    const episodeId = `${episode.season}-${episode.episode}`;
                    const isLocal = episode.local || false;
                    const cb = container.querySelector(`#episode-${episodeId}`);
                    if (cb) {
                        if (canSelectEpisode(isLocal, isChecked)) {
                            cb.checked = isChecked;
                            toggleEpisode(episode, isChecked);
                        }
                    }
                });
                updateCheckboxDimming();
            });
        }

        function renderMoviesTable() {
            const container = document.getElementById('episode-table-container');
            if (!availableMovies || availableMovies.length === 0) return;

            container.innerHTML = `
                <table class="episode-table">
                    <thead>
                        <tr>
                            <th class="episode-checkbox-cell">
                                <input type="checkbox" id="movies-section" title="Select all">
                            </th>
                            <th class="episode-number-cell">#</th>
                            <th>Title</th>
                            <th style="width:40px"></th>
                        </tr>
                    </thead>
                    <tbody></tbody>
                </table>
            `;

            const tbody = container.querySelector('tbody');
            const moviesCheckbox = container.querySelector('#movies-section');

            availableMovies.forEach((movie, index) => {
                const movieId = `movie-${movie.movie}`;
                const isLocal = movie.local || false;
                const tr = document.createElement('tr');
                let mvStateClass = '';
                if (isLocal) {
                    const mvProgress0 = (movie.local_path) ? (modalWatchProgress[movie.local_path] || null) : null;
                    const mvPct0 = mvProgress0 ? (mvProgress0.percentage || 0) : 0;
                    if (mvPct0 > 95) mvStateClass = ' episode-watched';
                    else if (mvPct0 > 5) mvStateClass = ' episode-started';
                }
                tr.className = 'episode-row' + (isLocal ? ' local-episode' : '') + mvStateClass;
                if (isLocal && movie.local_path) tr.dataset.localPath = movie.local_path;

                // Watch progress for this movie
                const mvProgress = (isLocal && movie.local_path) ? (modalWatchProgress[movie.local_path] || null) : null;
                const mvPct = mvProgress ? (mvProgress.percentage || 0) : 0;

                let localBadge = '';
                let playBtn = '';
                let castBtn = '';
                let progressHtml = '';
                if (isLocal) {
                    localBadge = ' <span class="episode-local-badge"><i class="fas fa-check-circle"></i></span>';
                    castBtn = `<button class="episode-cast-btn" title="Cast"><i class="fas fa-tv"></i></button>`;
                    if (mvPct > 95) {
                        playBtn = `<button class="episode-play-btn" title="Replay"><i class="fas fa-play"></i></button>`;
                    } else if (mvPct > 5) {
                        playBtn = `<button class="episode-play-btn episode-resume-btn" title="Resume from ${Math.round(mvPct)}%"><i class="fas fa-redo"></i></button>`;
                        progressHtml = `<span class="ep-progress-inline" title="${Math.round(mvPct)}% watched">
                            <span class="ep-progress-bar"><span class="ep-progress-fill" style="width:${Math.round(mvPct)}%"></span></span>
                        </span>`;
                    } else {
                        playBtn = `<button class="episode-play-btn" title="Play"><i class="fas fa-play"></i></button>`;
                    }
                }

                tr.innerHTML = `
                    <td class="episode-checkbox-cell">
                        <input type="checkbox" class="episode-checkbox" id="movie-${movieId}" data-local="${isLocal}" ${selectedEpisodes.has(movieId) ? 'checked' : ''}>
                    </td>
                    <td class="episode-number-cell">${index + 1}</td>
                    <td class="episode-title-cell">${formatEpisodeTitle(movie.title)}${localBadge}${progressHtml}</td>
                    <td class="episode-actions-cell">${castBtn}${playBtn}</td>
                `;

                const checkbox = tr.querySelector('.episode-checkbox');
                checkbox.addEventListener('change', () => {
                    if (!canSelectEpisode(isLocal, checkbox.checked)) {
                        checkbox.checked = false;
                        return;
                    }
                    toggleMovie(movie, checkbox.checked);
                    updateMoviesHeader(moviesCheckbox);
                    updateCheckboxDimming();
                });

                tr.addEventListener('click', (e) => {
                    if (e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON' || e.target.closest('.episode-play-btn')) return;
                    if (!canSelectEpisode(isLocal, !checkbox.checked)) return;
                    checkbox.checked = !checkbox.checked;
                    toggleMovie(movie, checkbox.checked);
                    updateMoviesHeader(moviesCheckbox);
                    updateCheckboxDimming();
                });

                // Play/resume and cast buttons for local movies
                const playButton = tr.querySelector('.episode-play-btn');
                if (playButton && isLocal && movie.local_path) {
                    playButton.addEventListener('click', (e) => {
                        e.stopPropagation();
                        const liveProg = modalWatchProgress[movie.local_path] || null;
                        const livePct = liveProg ? (liveProg.percentage || 0) : 0;
                        const startTime = (livePct > 5 && livePct < 95 && liveProg) ? liveProg.current_time : 0;
                        window.streamFile({ path: movie.local_path, name: movie.title }, startTime);
                    });
                }
                const castButton = tr.querySelector('.episode-cast-btn');
                if (castButton && isLocal && movie.local_path) {
                    castButton.addEventListener('click', (e) => {
                        e.stopPropagation();
                        openCastModalForFile({ path: movie.local_path, name: movie.title });
                    });
                }

                tbody.appendChild(tr);
            });

            updateMoviesHeader(moviesCheckbox);
            moviesCheckbox.addEventListener('change', () => {
                const isChecked = moviesCheckbox.checked;
                availableMovies.forEach(movie => {
                    const movieId = `movie-${movie.movie}`;
                    const isLocal = movie.local || false;
                    const cb = container.querySelector(`#movie-${movieId}`);
                    if (cb) {
                        if (canSelectEpisode(isLocal, isChecked)) {
                            cb.checked = isChecked;
                            toggleMovie(movie, isChecked);
                        }
                    }
                });
            });
        }

        function updateHeaderCheckbox(seasonNum, checkbox) {
            const season = availableEpisodes[seasonNum];
            if (!checkbox || !season) return;
            const keys = season.map(ep => `${ep.season}-${ep.episode}`);
            const selected = keys.filter(key => selectedEpisodes.has(key));
            checkbox.checked = selected.length === keys.length;
            checkbox.indeterminate = selected.length > 0 && selected.length < keys.length;
        }

        function updateMoviesHeader(checkbox) {
            if (!checkbox || !availableMovies || availableMovies.length === 0) return;
            const keys = availableMovies.map(m => `movie-${m.movie}`);
            const selected = keys.filter(key => selectedEpisodes.has(key));
            checkbox.checked = selected.length === keys.length;
            checkbox.indeterminate = selected.length > 0 && selected.length < keys.length;
        }
    }

    function toggleSeason(seasonNum) {
        const season = availableEpisodes[seasonNum];
        const seasonCheckbox = document.getElementById(`season-${seasonNum}`);
        const isChecked = seasonCheckbox.checked;

        season.forEach(episode => {
            const episodeId = `${episode.season}-${episode.episode}`;
            const episodeCheckbox = document.getElementById(`episode-${episodeId}`);

            if (episodeCheckbox) {
                episodeCheckbox.checked = isChecked;
                toggleEpisode(episode, isChecked);
            }
        });
    }

    function toggleEpisode(episode, isSelected) {
        const episodeKey = `${episode.season}-${episode.episode}`;

        if (isSelected) {
            selectedEpisodes.add(episodeKey);
        } else {
            selectedEpisodes.delete(episodeKey);
        }

        // Update season and series checkbox state
        updateSeasonCheckboxState(episode.season);
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function updateSeasonCheckboxState(seasonNum) {
        const season = availableEpisodes[seasonNum];
        const seasonCheckbox = document.getElementById(`season-${seasonNum}`);

        if (!seasonCheckbox || !season) return;

        const seasonEpisodes = season.map(ep => `${ep.season}-${ep.episode}`);
        const selectedInSeason = seasonEpisodes.filter(key => selectedEpisodes.has(key));

        if (selectedInSeason.length === seasonEpisodes.length) {
            seasonCheckbox.checked = true;
            seasonCheckbox.indeterminate = false;
        } else if (selectedInSeason.length > 0) {
            seasonCheckbox.checked = false;
            seasonCheckbox.indeterminate = true;
        } else {
            seasonCheckbox.checked = false;
            seasonCheckbox.indeterminate = false;
        }
    }

    function updateSeriesCheckboxState() {
        const checkbox = document.getElementById('series-select-all');
        if (!checkbox) return;
        const allKeys = Object.values(availableEpisodes).flat().map(ep => `${ep.season}-${ep.episode}`);
        const movieKeys = (availableMovies || []).map(m => `movie-${m.movie}`);
        const total = allKeys.concat(movieKeys);
        if (total.length === 0) return;
        const selected = total.filter(k => selectedEpisodes.has(k)).length;
        if (selected === total.length) {
            checkbox.checked = true;
            checkbox.indeterminate = false;
        } else if (selected > 0) {
            checkbox.checked = false;
            checkbox.indeterminate = true;
        } else {
            checkbox.checked = false;
            checkbox.indeterminate = false;
        }
    }

    function toggleMovies() {
        const moviesCheckbox = document.getElementById('movies-section');
        const isChecked = moviesCheckbox.checked;

        availableMovies.forEach(movie => {
            const movieId = `movie-${movie.movie}`;
            const movieCheckbox = document.getElementById(`movie-${movieId}`);

            if (movieCheckbox) {
                movieCheckbox.checked = isChecked;
                toggleMovie(movie, isChecked);
            }
        });
    }

    function toggleMovie(movie, isSelected) {
        const movieKey = `movie-${movie.movie}`;

        if (isSelected) {
            selectedEpisodes.add(movieKey);
        } else {
            selectedEpisodes.delete(movieKey);
        }

        // Update movies section and series checkbox state
        updateMoviesCheckboxState();
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function updateMoviesCheckboxState() {
        const moviesCheckbox = document.getElementById('movies-section');

        if (!moviesCheckbox || !availableMovies || availableMovies.length === 0) return;

        const movieKeys = availableMovies.map(movie => `movie-${movie.movie}`);
        const selectedMovies = movieKeys.filter(key => selectedEpisodes.has(key));

        if (selectedMovies.length === movieKeys.length) {
            moviesCheckbox.checked = true;
            moviesCheckbox.indeterminate = false;
        } else if (selectedMovies.length > 0) {
            moviesCheckbox.checked = false;
            moviesCheckbox.indeterminate = true;
        } else {
            moviesCheckbox.checked = false;
            moviesCheckbox.indeterminate = false;
        }
    }

    // Selection mode logic: local episodes → delete mode, online → download mode
    function canSelectEpisode(isLocal, wantChecked) {
        if (!wantChecked) return true; // Always allow unchecking
        if (selectionMode === null) return true; // No mode set yet
        if (isLocal && selectionMode === 'local') return true;
        if (!isLocal && selectionMode === 'online') return true;
        return false; // Mismatched mode
    }

    function updateSelectionMode() {
        if (selectedEpisodes.size === 0) {
            selectionMode = null;
            updateActionButton();
            updateCheckboxDimming();
            return;
        }
        // Determine mode from first selected item
        // Check all episodes and movies for a local match
        let hasLocal = false;
        selectedEpisodes.forEach(key => {
            if (key.startsWith('movie-')) {
                const movie = availableMovies.find(m => `movie-${m.movie}` === key);
                if (movie && movie.local) hasLocal = true;
            } else {
                const [s, e] = key.split('-').map(Number);
                const season = availableEpisodes[s];
                if (season) {
                    const ep = season.find(ep => ep.season === s && ep.episode === e);
                    if (ep && ep.local) hasLocal = true;
                }
            }
        });
        selectionMode = hasLocal ? 'local' : 'online';
        updateActionButton();
        updateCheckboxDimming();
    }

    function updateActionButton() {
        if (selectionMode === 'local') {
            confirmDownload.textContent = 'Delete Selected';
            confirmDownload.className = 'primary-btn danger-btn';
        } else {
            confirmDownload.textContent = 'Start Download';
            confirmDownload.className = 'primary-btn';
        }
    }

    function updateCheckboxDimming() {
        const allCheckboxCells = document.querySelectorAll('#episode-tree .episode-checkbox-cell');
        allCheckboxCells.forEach(cell => {
            const cb = cell.querySelector('.episode-checkbox');
            if (!cb) return;
            const isLocal = cb.dataset.local === 'true';
            if (selectionMode === null || (isLocal && selectionMode === 'local') || (!isLocal && selectionMode === 'online')) {
                cell.classList.remove('dimmed');
            } else {
                cell.classList.add('dimmed');
            }
        });
    }

    function selectAllEpisodes() {
        // Select all episodes across all seasons (updates Set for hidden seasons too)
        Object.values(availableEpisodes).flat().forEach(episode => {
            const episodeKey = `${episode.season}-${episode.episode}`;
            selectedEpisodes.add(episodeKey);
            const cb = document.getElementById(`episode-${episodeKey}`);
            if (cb) cb.checked = true;
        });

        // Select all movies
        availableMovies.forEach(movie => {
            const movieKey = `movie-${movie.movie}`;
            selectedEpisodes.add(movieKey);
            const cb = document.getElementById(`movie-${movieKey}`);
            if (cb) cb.checked = true;
        });

        Object.keys(availableEpisodes).forEach(sNum => updateSeasonCheckboxState(sNum));
        updateMoviesCheckboxState();
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function selectNotInLibrary() {
        selectedEpisodes.clear();
        document.querySelectorAll('.episode-checkbox').forEach(cb => { cb.checked = false; cb.indeterminate = false; });
        Object.values(availableEpisodes).flat().forEach(episode => {
            if (!episode.local) {
                const key = `${episode.season}-${episode.episode}`;
                selectedEpisodes.add(key);
                const cb = document.getElementById(`episode-${key}`);
                if (cb) cb.checked = true;
            }
        });
        availableMovies.forEach(movie => {
            if (!movie.local) {
                const key = `movie-${movie.movie}`;
                selectedEpisodes.add(key);
                const cb = document.getElementById(`movie-${key}`);
                if (cb) cb.checked = true;
            }
        });
        Object.keys(availableEpisodes).forEach(sNum => updateSeasonCheckboxState(sNum));
        updateMoviesCheckboxState();
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function selectSeasonEpisodes(targetSeason) {
        selectedEpisodes.clear();
        document.querySelectorAll('.episode-checkbox').forEach(cb => { cb.checked = false; cb.indeterminate = false; });
        const season = availableEpisodes[targetSeason];
        if (season) {
            season.forEach(episode => {
                if (!episode.local) {
                    const key = `${episode.season}-${episode.episode}`;
                    selectedEpisodes.add(key);
                    const cb = document.getElementById(`episode-${key}`);
                    if (cb) cb.checked = true;
                }
            });
        }
        Object.keys(availableEpisodes).forEach(sNum => updateSeasonCheckboxState(sNum));
        updateMoviesCheckboxState();
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function selectFirstN(n) {
        selectedEpisodes.clear();
        document.querySelectorAll('.episode-checkbox').forEach(cb => { cb.checked = false; cb.indeterminate = false; });
        let count = 0;
        const sortedSeasons = Object.keys(availableEpisodes).sort((a, b) => Number(a) - Number(b));
        outer: for (const sNum of sortedSeasons) {
            const sorted = availableEpisodes[sNum].slice().sort((a, b) => a.episode - b.episode);
            for (const episode of sorted) {
                if (count >= n) break outer;
                if (!episode.local) {
                    const key = `${episode.season}-${episode.episode}`;
                    selectedEpisodes.add(key);
                    const cb = document.getElementById(`episode-${key}`);
                    if (cb) cb.checked = true;
                    count++;
                }
            }
        }
        Object.keys(availableEpisodes).forEach(sNum => updateSeasonCheckboxState(sNum));
        updateSeriesCheckboxState();
        updateSelectedCount();
        updateSelectionMode();
    }

    function deselectAllEpisodes() {
        selectedEpisodes.clear();

        // Uncheck all checkboxes
        document.querySelectorAll('.episode-checkbox, .season-checkbox').forEach(checkbox => {
            checkbox.checked = false;
            checkbox.indeterminate = false;
        });

        updateSeriesCheckboxState();
        updateSelectedCount();
    }

    function updateSelectedCount() {
        const count = selectedEpisodes.size;

        // Count episodes and movies separately for better display
        const episodeCount = Array.from(selectedEpisodes).filter(key => !key.startsWith('movie-')).length;
        const movieCount = Array.from(selectedEpisodes).filter(key => key.startsWith('movie-')).length;

        let countText = '';
        if (episodeCount > 0 && movieCount > 0) {
            countText = `${episodeCount} episode${episodeCount !== 1 ? 's' : ''} and ${movieCount} movie${movieCount !== 1 ? 's' : ''} selected`;
        } else if (episodeCount > 0) {
            countText = `${episodeCount} episode${episodeCount !== 1 ? 's' : ''} selected`;
        } else if (movieCount > 0) {
            countText = `${movieCount} movie${movieCount !== 1 ? 's' : ''} selected`;
        } else {
            countText = 'No items selected';
        }

        selectedEpisodeCount.textContent = countText;

        // Enable/disable download button based on selection
        confirmDownload.disabled = count === 0;
    }

    function startDownload() {
        if (!currentDownloadData || selectedEpisodes.size === 0) {
            showNotification('Please select at least one episode or movie', 'error');
            return;
        }

        // DELETE MODE: handle local file deletion
        if (selectionMode === 'local') {
            if (!confirm(`Delete ${selectedEpisodes.size} selected file(s)?`)) return;

            confirmDownload.disabled = true;
            confirmDownload.textContent = 'Deleting...';

            // Collect local file paths from selected episodes/movies
            const localPaths = [];
            selectedEpisodes.forEach(key => {
                if (key.startsWith('movie-')) {
                    const movieNum = key.split('-')[1];
                    const movie = availableMovies.find(m => m.movie == movieNum);
                    if (movie && movie.local_path) localPaths.push(movie.local_path);
                } else {
                    const [s, e] = key.split('-').map(Number);
                    const ep = availableEpisodes[s]?.find(ep => ep.season === s && ep.episode === e);
                    if (ep && ep.local_path) localPaths.push(ep.local_path);
                }
            });

            const deletions = localPaths.map(path =>
                fetch('/api/files/delete', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ path })
                }).then(r => r.json())
            );

            Promise.all(deletions)
                .then(results => {
                    const successCount = results.filter(r => r.success).length;
                    showNotification(`${successCount} file(s) deleted`, 'success');
                    // Re-open modal to refresh state
                    const d = currentDownloadData;
                    hideDownloadModal();
                    showDownloadModal(d.anime, d.episode, d.url, d.cover, d.folderPath);
                })
                .catch(error => {
                    console.error('Delete error:', error);
                    showNotification('Failed to delete some files', 'error');
                })
                .finally(() => {
                    confirmDownload.disabled = false;
                    confirmDownload.textContent = 'Delete Selected';
                });
            return;
        }

        // DOWNLOAD MODE
        confirmDownload.disabled = true;
        confirmDownload.textContent = 'Starting...';

        // Collect selected episode and movie metadata
        const selectedEpisodesList = [];
        selectedEpisodes.forEach(episodeKey => {
            if (episodeKey.startsWith('movie-')) {
                const movieNum = episodeKey.split('-')[1];
                const movieData = availableMovies.find(movie => movie.movie == movieNum);
                if (movieData) {
                    selectedEpisodesList.push({ url: movieData.url });
                }
            } else {
                const [season, episode] = episodeKey.split('-').map(Number);
                const episodeData = availableEpisodes[season]?.find(ep => ep.season === season && ep.episode === episode);
                if (episodeData) {
                    const epEntry = { url: episodeData.url, season: episodeData.season, episode: episodeData.episode };
                    if (episodeData.all_urls && episodeData.all_urls.length > 1) {
                        epEntry.all_urls = episodeData.all_urls;
                    }
                    selectedEpisodesList.push(epEntry);
                }
            }
        });
        selectedEpisodesList.sort((a, b) => {
            if ((a.season || 0) !== (b.season || 0)) return (a.season || 0) - (b.season || 0);
            return (a.episode || 0) - (b.episode || 0);
        });

        // Get language from flag buttons
        const selectedLanguage = getSelectedLanguage() || (currentDownloadData.site === 's.to' ? 'German Dub' : 'German Sub');

        const requestPayload = {
            episodes: selectedEpisodesList,
            language: selectedLanguage,
            provider: 'auto',
            anime_title: currentDownloadData.anime,
            cover: currentDownloadData.cover || ''
        };

        fetch('/api/download', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestPayload)
        })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                hideDownloadModal();
                startQueueTracking();
                showQueueMiniPopup();
            } else {
                showNotification(data.error || 'Download failed to start', 'error');
            }
        })
        .catch(error => {
            console.error('Download error:', error);
            showNotification('Failed to start download', 'error');
        })
        .finally(() => {
            confirmDownload.disabled = false;
            confirmDownload.textContent = 'Start Download';
        });
    }

    function showLoadingState() {
        homeContent.style.display = 'none';
        localFiles.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'none';
        emptyState.style.display = 'none';
        resultsSection.style.display = 'none';
        loadingSection.style.display = 'block';
    }

    function hideLoadingState() {
        loadingSection.style.display = 'none';
    }

    function showResultsSection() {
        homeContent.style.display = 'none';
        localFiles.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'none';
        emptyState.style.display = 'none';
        loadingSection.style.display = 'none';
        resultsSection.style.display = 'block';
    }

    function showEmptyState() {
        homeContent.style.display = 'none';
        localFiles.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'none';
        resultsSection.style.display = 'none';
        loadingSection.style.display = 'none';
        emptyState.style.display = 'block';
    }

    function showHomeContent() {
        resultsSection.style.display = 'none';
        localFiles.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'none';
        loadingSection.style.display = 'none';
        emptyState.style.display = 'none';
        homeContent.style.display = 'block';
    }

    function toggleFolderIcon() {
        const icon = document.querySelector('#file-browser-btn i');
        if (!icon) return;
        icon.classList.toggle('fa-folder');
        icon.classList.toggle('fa-folder-open');
    }

    function showLocalFiles() {
        homeContent.style.display = 'none';
        resultsSection.style.display = 'none';
        loadingSection.style.display = 'none';
        emptyState.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'none';
        localFiles.style.display = 'block';
    }

    function showSubscriptionsPanel() {
        homeContent.style.display = 'none';
        resultsSection.style.display = 'none';
        loadingSection.style.display = 'none';
        emptyState.style.display = 'none';
        localFiles.style.display = 'none';
        if (subscriptionsPanel) subscriptionsPanel.style.display = 'block';
    }

    function formatEpisodeTitle(title) {
        const idx = title.indexOf(' / ');
        if (idx === -1) return escapeHtml(title);
        const de = title.slice(0, idx);
        const en = title.slice(idx + 3);
        return `${escapeHtml(de)} / <span class="episode-title-eng">${escapeHtml(en)}</span>`;
    }

    function groupItemsByTitle(items) {
        const groups = {};
        const order = [];
        items.forEach(item => {
            const title = item.anime_title;
            if (!groups[title]) {
                groups[title] = [];
                order.push(title);
            }
            groups[title].push(item);
        });
        return order.map(title => ({
            title: title,
            items: groups[title],
            isSingle: groups[title].length === 1
        }));
    }

    function computeGroupStats(groupItems) {
        const totalEpisodes = groupItems.length;
        const completedEpisodes = groupItems.filter(i => i.status === 'completed').length;
        const failedEpisodes = groupItems.filter(i => i.status === 'failed' || i.status === 'error' || i.status === 'cancelled').length;
        const downloadingItems = groupItems.filter(i => i.status === 'downloading');
        const queuedItems = groupItems.filter(i => i.status === 'queued');

        let totalProgress = 0;
        groupItems.forEach(item => {
            if (item.status === 'completed') {
                totalProgress += 100;
            } else if (item.status === 'downloading') {
                totalProgress += (item.current_episode_progress || 0);
            }
        });
        const aggregateProgress = totalEpisodes > 0 ? totalProgress / totalEpisodes : 0;

        let groupStatus;
        if (downloadingItems.length > 0) {
            groupStatus = 'downloading';
        } else if (queuedItems.length > 0) {
            groupStatus = 'queued';
        } else if (completedEpisodes === totalEpisodes) {
            groupStatus = 'completed';
        } else if (failedEpisodes > 0) {
            groupStatus = 'failed';
        } else {
            groupStatus = 'queued';
        }

        return { totalEpisodes, completedEpisodes, aggregateProgress, groupStatus };
    }

    function startQueueTracking() {
        // Start polling for queue status updates
        progressInterval = setInterval(updateQueueDisplay, 2000); // Poll every 2 seconds
        updateQueueDisplay(); // Initial update
    }

    function checkQueueStatus() {
        // Check queue status on page load to show any active downloads
        fetch('/api/queue-status')
            .then(response => response.json())
            .then(data => {
                if (data.success && data.queue) {
                    const activeItems = data.queue.active || [];
                    const completedItems = data.queue.completed || [];
                    const pendingItems = data.queue.queued || [];

                    if (activeItems.length > 0 || completedItems.length > 0 || pendingItems.length > 0) {
                        // There are downloads to show, start tracking
                        startQueueTracking();
                    }
                }
            })
            .catch(error => {
                console.error('Initial queue status check error:', error);
            });
    }

    function updateQueueDisplay() {
        fetch('/api/queue-status')
            .then(response => response.json())
            .then(data => {
                if (data.success && data.queue) {
                    const activeItems = data.queue.active || [];
                    const completedItems = data.queue.completed || [];
                    const { queued: queuedFromActive, active } = splitQueueItems(activeItems);
                    const queued = [...(data.queue.queued || []), ...queuedFromActive];
                    const successItems = completedItems.filter(i => i.status === 'completed');
                    const failedItems = completedItems.filter(i => i.status === 'error' || i.status === 'failed' || i.status === 'cancelled');
                    const pendingCount = queued.length + active.length;
                    const hasContent = queued.length > 0 || active.length > 0 || successItems.length > 0 || failedItems.length > 0;

                    // Update modal content
                    if (hasContent) {
                        queueModalEmpty.style.display = 'none';

                        if (queued.length > 0) {
                            queuedDownloads.style.display = 'block';
                            updateQueueList(queuedQueueList, queued, 'queued');
                        } else {
                            queuedDownloads.style.display = 'none';
                        }

                        if (active.length > 0) {
                            activeDownloads.style.display = 'block';
                            updateQueueList(activeQueueList, active, 'active');
                        } else {
                            activeDownloads.style.display = 'none';
                        }

                        if (successItems.length > 0) {
                            completedDownloads.style.display = 'block';
                            updateQueueList(completedQueueList, successItems, 'completed');
                        } else {
                            completedDownloads.style.display = 'none';
                        }

                        if (failedItems.length > 0 && failedDownloads) {
                            failedDownloads.style.display = 'block';
                            updateQueueList(failedQueueList, failedItems, 'completed');
                        } else if (failedDownloads) {
                            failedDownloads.style.display = 'none';
                        }
                    } else {
                        queueModalEmpty.style.display = 'block';
                        queuedDownloads.style.display = 'none';
                        activeDownloads.style.display = 'none';
                        completedDownloads.style.display = 'none';
                        if (failedDownloads) failedDownloads.style.display = 'none';

                        if (progressInterval) {
                            clearInterval(progressInterval);
                            progressInterval = null;
                        }
                    }

                    // Update navbar button badge and animation
                    updateDownloadBadge(pendingCount, active.length, successItems, failedItems);

                    // Clean up expandedGroups for titles no longer in the queue
                    const currentTitles = new Set([
                        ...queued.map(i => i.anime_title),
                        ...active.map(i => i.anime_title),
                        ...successItems.map(i => i.anime_title),
                        ...failedItems.map(i => i.anime_title)
                    ]);
                    expandedGroups.forEach(title => {
                        if (!currentTitles.has(title)) {
                            expandedGroups.delete(title);
                        }
                    });
                }
            })
            .catch(error => {
                console.error('Queue status update error:', error);
            });
    }

    function updateDownloadBadge(pendingCount, activeCount, successItems, failedItems) {
        const hasCompleted = successItems.length > 0;
        const hasFailed = failedItems.length > 0;

        if (pendingCount > 0) {
            downloadBadge.textContent = pendingCount;
            downloadBadge.className = 'download-badge';
            downloadBadge.style.display = 'block';
            if (activeCount > 0) {
                downloadQueueBtn.classList.add('downloading');
            } else {
                downloadQueueBtn.classList.remove('downloading');
            }
        } else if (hasFailed && !hasCompleted) {
            downloadBadge.innerHTML = '<i class="fas fa-exclamation" style="font-size: 0.55rem;"></i>';
            downloadBadge.className = 'download-badge failed';
            downloadBadge.style.display = 'block';
            downloadQueueBtn.classList.remove('downloading');
        } else if (hasCompleted) {
            downloadBadge.innerHTML = hasFailed
                ? '<i class="fas fa-exclamation" style="font-size: 0.55rem;"></i>'
                : '<i class="fas fa-check" style="font-size: 0.55rem;"></i>';
            downloadBadge.className = hasFailed ? 'download-badge failed' : 'download-badge completed';
            downloadBadge.style.display = 'block';
            downloadQueueBtn.classList.remove('downloading');
        } else {
            downloadBadge.style.display = 'none';
            downloadQueueBtn.classList.remove('downloading');
        }
    }

    let miniPopupTimeout = null;

    function showQueueMiniPopup() {
        // Remove existing popup if any
        const existing = document.getElementById('queue-mini-popup');
        if (existing) {
            existing.remove();
            if (miniPopupTimeout) clearTimeout(miniPopupTimeout);
        }

        // Fetch current queue to show latest items
        fetch('/api/queue-status')
            .then(r => r.json())
            .then(data => {
                if (!data.success || !data.queue) return;

                const activeItems = data.queue.active || [];
                const pendingItems = data.queue.queued || [];
                const { queued: queuedFromActive, active } = splitQueueItems(activeItems);
                const allVisible = [...pendingItems, ...queuedFromActive, ...active];
                if (allVisible.length === 0) return;

                // Take the last 3 items
                const items = allVisible.slice(-3);

                const popup = document.createElement('div');
                popup.id = 'queue-mini-popup';
                popup.className = 'queue-mini-popup';

                let itemsHtml = items.map(item => `
                    <div class="queue-mini-item">
                        <div class="queue-mini-icon"><i class="fas fa-download"></i></div>
                        <div class="queue-mini-info">
                            <div class="queue-mini-title">${escapeHtml(item.anime_title)}</div>
                            <div class="queue-mini-status">${item.status}</div>
                        </div>
                    </div>
                `).join('');

                popup.innerHTML = itemsHtml;

                // Position below the download queue button
                const btn = document.getElementById('download-queue-btn');
                const rect = btn.getBoundingClientRect();
                popup.style.top = (rect.bottom + 8) + 'px';
                popup.style.right = (window.innerWidth - rect.right) + 'px';

                document.body.appendChild(popup);

                // Trigger entrance animation
                requestAnimationFrame(() => popup.classList.add('visible'));

                // Auto-close after 3 seconds
                miniPopupTimeout = setTimeout(() => {
                    popup.classList.remove('visible');
                    popup.addEventListener('transitionend', () => popup.remove(), { once: true });
                    // Fallback removal in case transitionend doesn't fire
                    setTimeout(() => { if (popup.parentNode) popup.remove(); }, 400);
                }, 3000);
            })
            .catch(() => {});
    }

    function updateQueueList(container, items, type) {
        container.innerHTML = '';
        const groups = groupItemsByTitle(items);

        // Auto-expand all groups on first render
        if (!queueGroupsInitialized && groups.some(g => !g.isSingle)) {
            groups.forEach(g => {
                if (!g.isSingle) expandedGroups.add(g.title);
            });
            queueGroupsInitialized = true;
        }

        groups.forEach(group => {
            if (group.isSingle) {
                container.appendChild(renderSingleQueueItem(group.items[0], type));
            } else {
                container.appendChild(renderQueueGroup(group, type));
            }
        });
    }

    function renderSingleQueueItem(item, sectionType = 'active') {
        const queueItem = document.createElement('div');
        queueItem.className = 'queue-item';

        const overallProgress = item.progress || 0;
        const episodeProgress = item.current_episode_progress || 0;
        const isDownloading = item.status === 'downloading';
        const isQueuedSection = sectionType === 'queued';
        const overallProgressClamped = Math.max(0, Math.min(100, overallProgress));
        const episodeProgressClamped = Math.max(0, Math.min(100, episodeProgress));
        const canCancel = isDownloading || isQueuedSection;
        const canRestart = item.status === 'error' || item.status === 'failed' || item.status === 'cancelled';

        const errorMsg = item.error || null;
        const statusLabels = {
            pending: 'Waiting in queue',
            fetching_links: 'Fetching links...',
            resolving: 'Resolving hoster...',
            extracting: 'Extracting stream...',
            downloading: `Downloading ${overallProgressClamped.toFixed(1)}%`,
            completed: 'Download completed',
            cancelled: 'Cancelled',
            error: errorMsg ? `Error: ${errorMsg}` : 'Download failed',
            failed: errorMsg ? `Failed: ${errorMsg}` : 'Download failed',
        };
        const detailText = statusLabels[item.status] || item.status;

        queueItem.innerHTML = `
            <div class="queue-item-header">
                <div class="queue-item-title">${escapeHtml(item.anime_title)}</div>
                <div class="queue-item-header-right">
                    ${canRestart ? `<button class="queue-restart-btn" data-id="${item.id}" title="Restart download"><i class="fas fa-redo"></i></button>` : ''}
                    ${canCancel ? `<button class="queue-cancel-btn" data-id="${item.id}" title="Cancel download"><i class="fas fa-times"></i></button>` : ''}
                    <div class="queue-item-status ${item.status}">${item.status}</div>
                </div>
            </div>
            ${isDownloading ? `
            <div class="queue-item-progress">
                <div class="queue-progress-bar">
                    <div class="queue-progress-fill" style="width: ${overallProgressClamped}%; transition: width 0.3s ease;"></div>
                </div>
                <div class="queue-progress-text">${overallProgressClamped.toFixed(1)}%</div>
            </div>
            <div class="queue-item-progress episode-progress">
                <div class="queue-progress-bar">
                    <div class="queue-progress-fill episode-progress-fill" style="width: ${episodeProgressClamped}%; transition: width 0.3s ease;"></div>
                </div>
            </div>
            ` : ''}
            <div class="queue-item-details">
                ${escapeHtml(detailText)}
            </div>
        `;

        const cancelBtn = queueItem.querySelector('.queue-cancel-btn');
        if (cancelBtn) {
            cancelBtn.addEventListener('click', () => {
                const queueId = cancelBtn.dataset.id;
                fetch(`/api/queue/cancel/${queueId}`, { method: 'POST' })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            showNotification('Download cancelled', 'info');
                            updateQueueDisplay();
                        } else {
                            showNotification(data.error || 'Failed to cancel', 'error');
                        }
                    })
                    .catch(() => showNotification('Failed to cancel download', 'error'));
            });
        }

        const restartBtn = queueItem.querySelector('.queue-restart-btn');
        if (restartBtn) {
            restartBtn.addEventListener('click', () => {
                const queueId = restartBtn.dataset.id;
                fetch(`/api/queue/restart/${queueId}`, { method: 'POST' })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            showNotification('Download restarted', 'success');
                            updateQueueDisplay();
                        } else {
                            showNotification(data.error || 'Failed to restart', 'error');
                        }
                    })
                    .catch(() => showNotification('Failed to restart download', 'error'));
            });
        }

        return queueItem;
    }

    function renderQueueGroup(group, sectionType = 'active') {
        const stats = computeGroupStats(group.items);
        const isExpanded = expandedGroups.has(group.title);
        const progressClamped = Math.max(0, Math.min(100, stats.aggregateProgress));
        const showProgressBar = sectionType === 'active' && (stats.groupStatus === 'downloading' || stats.groupStatus === 'queued');
        const canCancelAll = sectionType === 'queued' || group.items.some(i => i.status === 'downloading');

        const sortedItems = [...group.items].sort((a, b) => (a.episode_number || 0) - (b.episode_number || 0));

        const groupEl = document.createElement('div');
        groupEl.className = 'queue-group' + (isExpanded ? ' expanded' : '');

        groupEl.innerHTML = `
            <div class="queue-group-header">
                <div class="queue-group-header-left">
                    <i class="fas fa-chevron-right queue-group-chevron"></i>
                    <div class="queue-group-title">${escapeHtml(group.title)}</div>
                </div>
                <div class="queue-group-header-right">
                    <span class="queue-group-count">${stats.completedEpisodes}/${stats.totalEpisodes} episodes</span>
                    ${canCancelAll ? `<button class="queue-cancel-btn queue-group-cancel-btn" title="Cancel all episodes"><i class="fas fa-times"></i></button>` : ''}
                    <div class="queue-item-status ${stats.groupStatus}">${stats.groupStatus}</div>
                </div>
            </div>
            ${showProgressBar ? `
            <div class="queue-group-progress">
                <div class="queue-progress-bar">
                    <div class="queue-progress-fill" style="width: ${progressClamped}%; transition: width 0.3s ease;"></div>
                </div>
                <div class="queue-progress-text">${progressClamped.toFixed(1)}%</div>
            </div>
            ` : ''}
            <div class="queue-group-children" style="display: ${isExpanded ? 'block' : 'none'};"></div>
        `;

        const childrenContainer = groupEl.querySelector('.queue-group-children');
        sortedItems.forEach(item => {
            childrenContainer.appendChild(renderGroupChildItem(item, sectionType));
        });

        // Expand/collapse toggle
        const header = groupEl.querySelector('.queue-group-header');
        header.addEventListener('click', (e) => {
            if (e.target.closest('.queue-cancel-btn')) return;
            if (expandedGroups.has(group.title)) {
                expandedGroups.delete(group.title);
            } else {
                expandedGroups.add(group.title);
            }
            const children = groupEl.querySelector('.queue-group-children');
            const isNowExpanded = expandedGroups.has(group.title);
            children.style.display = isNowExpanded ? 'block' : 'none';
            groupEl.classList.toggle('expanded', isNowExpanded);
        });

        // Cancel-all handler
        const cancelAllBtn = groupEl.querySelector('.queue-group-cancel-btn');
        if (cancelAllBtn) {
            cancelAllBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                const cancellable = sectionType === 'queued' ? group.items : group.items.filter(i => i.status === 'downloading');
                Promise.all(cancellable.map(item =>
                    fetch(`/api/queue/cancel/${item.id}`, { method: 'POST' }).then(r => r.json())
                )).then(results => {
                    const successCount = results.filter(r => r.success).length;
                    showNotification(`Cancelled ${successCount} download(s)`, 'info');
                    updateQueueDisplay();
                }).catch(() => {
                    showNotification('Failed to cancel downloads', 'error');
                });
            });
        }

        return groupEl;
    }

    function renderGroupChildItem(item, sectionType = 'active') {
        const childEl = document.createElement('div');
        childEl.className = 'queue-group-child';

        const episodeProgress = item.current_episode_progress || 0;
        const episodeProgressClamped = Math.max(0, Math.min(100, episodeProgress));
        const isDownloading = item.status === 'downloading';
        const canCancel = sectionType === 'queued' || isDownloading;
        const canRestart = item.status === 'error' || item.status === 'failed' || item.status === 'cancelled';
        const isFailed = item.status === 'error' || item.status === 'failed';
        let episodeLabel;
        if (item.season != null && item.episode != null) {
            episodeLabel = `S${String(item.season).padStart(2,'0')}E${String(item.episode).padStart(2,'0')}`;
        } else if (item.episode_number) {
            episodeLabel = `Episode ${item.episode_number}`;
        } else {
            episodeLabel = `Download #${item.id.slice(0, 8)}`;
        }

        childEl.innerHTML = `
            <div class="queue-group-child-header">
                <span class="queue-group-child-label">${escapeHtml(episodeLabel)}</span>
                <div class="queue-item-header-right">
                    ${canRestart ? `<button class="queue-restart-btn" data-id="${item.id}" title="Restart download"><i class="fas fa-redo"></i></button>` : ''}
                    ${canCancel ? `<button class="queue-cancel-btn" data-id="${item.id}" title="Cancel download"><i class="fas fa-times"></i></button>` : ''}
                    <div class="queue-item-status ${item.status}">${item.status}</div>
                </div>
            </div>
            ${isDownloading ? `
            <div class="queue-item-progress episode-progress">
                <div class="queue-progress-bar">
                    <div class="queue-progress-fill episode-progress-fill" style="width: ${episodeProgressClamped}%; transition: width 0.3s ease;"></div>
                </div>
                <div class="queue-progress-text episode-progress-text">${episodeProgressClamped.toFixed(1)}%</div>
            </div>
            ` : ''}
            ${item.current_episode && isDownloading ? `
            <div class="queue-item-details">${escapeHtml(item.current_episode)}</div>
            ` : ''}
            ${isFailed && item.error ? `
            <div class="queue-item-details queue-item-error">${escapeHtml(item.error)}</div>
            ` : ''}
        `;

        const cancelBtn = childEl.querySelector('.queue-cancel-btn');
        if (cancelBtn) {
            cancelBtn.addEventListener('click', () => {
                const queueId = cancelBtn.dataset.id;
                fetch(`/api/queue/cancel/${queueId}`, { method: 'POST' })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            showNotification('Download cancelled', 'info');
                            updateQueueDisplay();
                        } else {
                            showNotification(data.error || 'Failed to cancel', 'error');
                        }
                    })
                    .catch(() => showNotification('Failed to cancel download', 'error'));
            });
        }

        const restartBtn = childEl.querySelector('.queue-restart-btn');
        if (restartBtn) {
            restartBtn.addEventListener('click', () => {
                const queueId = restartBtn.dataset.id;
                fetch(`/api/queue/restart/${queueId}`, { method: 'POST' })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            showNotification('Download restarted', 'success');
                            updateQueueDisplay();
                        } else {
                            showNotification(data.error || 'Failed to restart', 'error');
                        }
                    })
                    .catch(() => showNotification('Failed to restart download', 'error'));
            });
        }

        return childEl;
    }

    // --- Provider content cache (daily 6 AM renewal) ---

    function _cacheIsExpired(ts) {
        const now = Date.now();
        // Build today's 06:00:00 in local time
        const d = new Date();
        d.setHours(6, 0, 0, 0);
        const today6AM = d.getTime();
        // Expired if the cache was written before today's 6 AM and it is now at or after 6 AM
        if (ts < today6AM && now >= today6AM) return true;
        // Safety fallback: expire after 36 h regardless
        return now - ts > 36 * 60 * 60 * 1000;
    }

    function _cacheGet(key) {
        try {
            const raw = localStorage.getItem('anyloader_cache_' + key);
            if (!raw) return null;
            const entry = JSON.parse(raw);
            if (_cacheIsExpired(entry.ts)) { localStorage.removeItem('anyloader_cache_' + key); return null; }
            return entry.data;
        } catch (e) { return null; }
    }

    function _cacheSet(key, data) {
        try { localStorage.setItem('anyloader_cache_' + key, JSON.stringify({ ts: Date.now(), data })); } catch (e) {}
    }

    function loadPopularAndNewAnime() {
        // Show sections immediately; each column manages its own spinner.
        popularNewSections.style.display = 'block';
        showHomeContent();
        loadProviderAniworld();
        loadProviderSto();
        loadProviderMovie4k();
    }

    function _mergeProviderResults(primary, secondary, limit) {
        const seen = new Set(primary.map(x => (x.title || '').toLowerCase()));
        const merged = [...primary];
        for (const item of secondary) {
            const key = (item.title || '').toLowerCase();
            if (key && !seen.has(key)) {
                merged.push(item);
                seen.add(key);
            }
        }
        return merged.slice(0, limit);
    }

    function _providerFetch(apiUrl, popularGrid, newGrid, loadingEl, contentEl, btnId, force) {
        const cacheKey = btnId.replace('refresh-', '');
        const isSto = btnId === 'refresh-sto';

        // Serve from cache when not forced and cache is fresh
        if (!force) {
            const cached = _cacheGet(cacheKey);
            if (cached) {
                displayProviderContent(cached.popular || [], cached.new || [], popularGrid, newGrid);
                if (loadingEl) loadingEl.style.display = 'none';
                if (contentEl) contentEl.style.display = 'block';
                return;
            }
        }

        function showProviderError() {
            if (!contentEl) return;
            const msg = isSto
                ? `<div class="provider-error-state">
                       <i class="fas fa-shield-alt"></i>
                       <p>s.to could not be loaded.<br>
                          A <strong>Cloudflare challenge</strong> may be blocking requests.
                       </p>
                       <a href="https://s.to" target="_blank" rel="noopener" class="provider-error-link">
                           <i class="fas fa-external-link-alt"></i> Open s.to to solve it
                       </a>
                   </div>`
                : `<div class="provider-error-state">
                       <i class="fas fa-exclamation-circle"></i>
                       <p>Failed to load content. Try refreshing.</p>
                   </div>`;
            contentEl.innerHTML = msg;
            contentEl.style.display = 'block';
        }

        if (force) apiUrl += '?force=true';
        if (loadingEl) loadingEl.style.display = 'flex';
        if (contentEl) contentEl.style.display = 'none';
        const btn = document.getElementById(btnId);
        if (btn) { btn.disabled = true; btn.querySelector('i').classList.add('fa-spin'); }
        fetch(apiUrl)
            .then(response => response.json())
            .then(data => {
                if (!data || !data.success) { showProviderError(); return; }
                _cacheSet(cacheKey, { popular: data.popular || [], new: data.new || [] });
                displayProviderContent(data.popular || [], data.new || [], popularGrid, newGrid);
            })
            .catch(error => { console.error('Error loading', apiUrl, error); showProviderError(); })
            .finally(() => {
                if (loadingEl) loadingEl.style.display = 'none';
                if (contentEl) contentEl.style.display = 'block';
                if (btn) { btn.disabled = false; btn.querySelector('i').classList.remove('fa-spin'); }
            });
    }

    function loadProviderAniworld(force) {
        _providerFetch('/api/popular-new', popularAnimeGrid, newAnimeGrid,
            aniworldLoading, aniworldContent, 'refresh-aniworld', force);
    }

    function loadProviderSto(force) {
        const cacheKey = 'sto';
        if (!force) {
            const cached = _cacheGet(cacheKey);
            if (cached) {
                displayProviderContent(cached.popular || [], cached.new || [], popularStoGrid, newStoGrid);
                if (stoLoading) stoLoading.style.display = 'none';
                if (stoContent) stoContent.style.display = 'block';
                return;
            }
        }
        const qs = force ? '?force=true' : '';
        if (stoLoading) stoLoading.style.display = 'flex';
        if (stoContent) stoContent.style.display = 'none';
        const btn = document.getElementById('refresh-sto');
        if (btn) { btn.disabled = true; btn.querySelector('i').classList.add('fa-spin'); }
        Promise.all([
            fetch('/api/popular-new-sto' + qs).then(r => r.json()).catch(() => null),
            fetch('/api/popular-new-aether-series' + qs).then(r => r.json()).catch(() => null),
        ])
            .then(([stoData, aetherData]) => {
                const stoPopular = (stoData && stoData.success) ? (stoData.popular || []) : [];
                const stoNew = (stoData && stoData.success) ? (stoData.new || []) : [];
                const aetherPopular = (aetherData && aetherData.success) ? (aetherData.popular || []) : [];
                const aetherNew = (aetherData && aetherData.success) ? (aetherData.new || []) : [];
                const popular = _mergeProviderResults(stoPopular, aetherPopular, 8);
                const newItems = _mergeProviderResults(stoNew, aetherNew, 8);
                if (popular.length === 0 && newItems.length === 0 && stoData && !stoData.success) {
                    if (stoContent) {
                        stoContent.innerHTML = `<div class="provider-error-state">
                            <i class="fas fa-shield-alt"></i>
                            <p>s.to could not be loaded.<br>
                               A <strong>Cloudflare challenge</strong> may be blocking requests.
                            </p>
                            <a href="https://s.to" target="_blank" rel="noopener" class="provider-error-link">
                                <i class="fas fa-external-link-alt"></i> Open s.to to solve it
                            </a>
                        </div>`;
                        stoContent.style.display = 'block';
                        return;
                    }
                }
                _cacheSet(cacheKey, { popular, new: newItems });
                displayProviderContent(popular, newItems, popularStoGrid, newStoGrid);
            })
            .catch(error => console.error('Error loading Series column', error))
            .finally(() => {
                if (stoLoading) stoLoading.style.display = 'none';
                if (stoContent) stoContent.style.display = 'block';
                if (btn) { btn.disabled = false; btn.querySelector('i').classList.remove('fa-spin'); }
            });
    }

    function loadProviderMovie4k(force) {
        const cacheKey = 'movie4k';

        // Serve from cache when not forced and cache is fresh
        if (!force) {
            const cached = _cacheGet(cacheKey);
            if (cached) {
                displayProviderContent(cached.popular || [], cached.new || [], popularMovie4kGrid, newMovie4kGrid);
                if (movie4kLoading) movie4kLoading.style.display = 'none';
                if (movie4kContent) movie4kContent.style.display = 'block';
                return;
            }
        }

        const qs = force ? '?force=true' : '';
        if (movie4kLoading) movie4kLoading.style.display = 'flex';
        if (movie4kContent) movie4kContent.style.display = 'none';
        const btn = document.getElementById('refresh-movie4k');
        if (btn) { btn.disabled = true; btn.querySelector('i').classList.add('fa-spin'); }
        Promise.all([
            fetch('/api/popular-new-movie4k' + qs).then(r => r.json()).catch(() => null),
            fetch('/api/popular-new-filmpalast' + qs).then(r => r.json()).catch(() => null),
            fetch('/api/popular-new-aether' + qs).then(r => r.json()).catch(() => null),
        ])
            .then(([movie4kData, filmpalastData, aetherData]) => {
                const m4kPopular = (movie4kData && movie4kData.success) ? (movie4kData.popular || []) : [];
                const fpNew = (filmpalastData && filmpalastData.success) ? (filmpalastData.new || []) : [];
                const aetherPopular = (aetherData && aetherData.success) ? (aetherData.popular || []) : [];
                const aetherNew = (aetherData && aetherData.success) ? (aetherData.new || []) : [];
                const popular = _mergeProviderResults(m4kPopular, aetherPopular, 8);
                const newItems = _mergeProviderResults(fpNew, aetherNew, 8);
                _cacheSet(cacheKey, { popular, new: newItems });
                displayProviderContent(popular, newItems, popularMovie4kGrid, newMovie4kGrid);
            })
            .catch(error => console.error('Error loading Movies column', error))
            .finally(() => {
                if (movie4kLoading) movie4kLoading.style.display = 'none';
                if (movie4kContent) movie4kContent.style.display = 'block';
                if (btn) { btn.disabled = false; btn.querySelector('i').classList.remove('fa-spin'); }
            });
    }

    function displayProviderContent(popularItems, newItems, popularGrid, newGrid) {
        if (popularGrid) {
            popularGrid.innerHTML = '';
            popularItems.slice(0, 8).forEach(item => {
                popularGrid.appendChild(createHomeAnimeCard(item));
            });
        }
        if (newGrid) {
            newGrid.innerHTML = '';
            newItems.slice(0, 8).forEach(item => {
                newGrid.appendChild(createHomeAnimeCard(item));
            });
        }
    }

    function createHomeAnimeCard(anime) {
        const card = document.createElement('div');
        card.className = 'home-anime-card';

        const defaultCover = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjMwMCIgdmlld0JveD0iMCAwIDIwMCAzMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMzAwIiBmaWxsPSIjMzMzIi8+CjxwYXRoIGQ9Ik0xMDAgMTUwTDEyMCAxNzBMMTAwIDE5MFY3MGwyMCAyMEwxMDAgMTEwVjE1MFoiIGZpbGw9IiM2NjYiLz4KPC9zdmc+';

        // Replace image size from 150x225 to 220x330 for higher resolution
        let coverUrl = anime.cover || defaultCover;
        if (coverUrl.includes('_150x225.png')) {
            coverUrl = coverUrl.replace('_150x225.png', '_220x330.png');
        } else if (coverUrl.includes('_150x225.jpg')) {
            coverUrl = coverUrl.replace('_150x225.jpg', '_220x330.jpg');
        }
        // Normalize relative/protocol-relative URLs (same as download modal)
        if (coverUrl && !coverUrl.startsWith('data:') && !coverUrl.startsWith('http') && !coverUrl.startsWith('/api/')) {
            if (coverUrl.startsWith('//')) {
                coverUrl = 'https:' + coverUrl;
            } else if (coverUrl.startsWith('/')) {
                const siteBase = { 'aniworld.to': 'https://aniworld.to', 's.to': 'https://s.to', 'movie4k.sx': 'https://movie4k.sx' };
                coverUrl = (siteBase[anime.site] || 'https://aniworld.to') + coverUrl;
            }
        }

        // Truncate title at word boundaries to stay under 68 characters total
        let displayTitle = anime.title;
        if (displayTitle && displayTitle.length > 65) {
            let truncateAt = displayTitle.lastIndexOf(' ', 65);
            if (truncateAt === -1 || truncateAt < 30) truncateAt = 65;
            displayTitle = displayTitle.substring(0, truncateAt) + '...';
        }

        card.innerHTML = `
            <div class="home-anime-cover">
                <img src="${coverUrl}" alt="${escapeHtml(anime.title || '')}" loading="lazy"
                     onerror="this.src='${defaultCover}'">
            </div>
            <div class="home-anime-title" title="${escapeHtml(anime.title || '')}">
                ${escapeHtml(displayTitle || '')}
            </div>
        `;

        card.addEventListener('click', () => {
            if (anime.url) {
                const isMovie = anime.url.includes('movie4k') || anime.url.includes('/movie/');
                const episodeLabel = isMovie ? 'Movie' : 'Series';
                showDownloadModal(anime.title, episodeLabel, anime.url, anime.cover);
            } else {
                searchInput.value = anime.title;
                performSearch();
            }
        });

        return card;
    }


    // Theme functions
    function initializeTheme() {
        // Check if user has a saved theme preference, default to dark mode
        const savedTheme = localStorage.getItem('theme') || 'dark';
        setTheme(savedTheme);
    }

    // Accent color functions
    function initializeAccentColor() {
        const savedColor = localStorage.getItem('accentColor') || 'purple';
        if (savedColor === 'custom') {
            const customColor = localStorage.getItem('customColor') || '#667eea';
            applyAccentColor(customColor, true);
        } else {
            applyAccentColor(savedColor);
        }
    }

    function applyAccentColor(color, isCustom = false) {
        const colors = {
            purple: { primary: '#667eea', secondary: '#764ba2', rgb: '102, 126, 234' },
            blue: { primary: '#3b82f6', secondary: '#1d4ed8', rgb: '59, 130, 246' },
            green: { primary: '#10b981', secondary: '#059669', rgb: '16, 185, 129' },
            orange: { primary: '#f59e0b', secondary: '#d97706', rgb: '245, 158, 11' },
            red: { primary: '#ef4444', secondary: '#dc2626', rgb: '239, 68, 68' },
            pink: { primary: '#ec4899', secondary: '#db2777', rgb: '236, 72, 153' },
            cyan: { primary: '#06b6d4', secondary: '#0891b2', rgb: '6, 182, 212' }
        };

        let selected;

        if (isCustom || color.startsWith('#')) {
            // Handle custom hex color
            const hex = color.replace('#', '');
            const r = parseInt(hex.substring(0, 2), 16);
            const g = parseInt(hex.substring(2, 4), 16);
            const b = parseInt(hex.substring(4, 6), 16);

            // Generate a darker shade for secondary (multiply by 0.8)
            const r2 = Math.floor(r * 0.8);
            const g2 = Math.floor(g * 0.8);
            const b2 = Math.floor(b * 0.8);
            const secondary = `#${r2.toString(16).padStart(2, '0')}${g2.toString(16).padStart(2, '0')}${b2.toString(16).padStart(2, '0')}`;

            selected = {
                primary: color,
                secondary: secondary,
                rgb: `${r}, ${g}, ${b}`
            };
        } else {
            selected = colors[color] || colors.purple;
        }

        document.documentElement.style.setProperty('--accent-primary', selected.primary);
        document.documentElement.style.setProperty('--accent-secondary', selected.secondary);
        document.documentElement.style.setProperty('--accent-primary-rgb', selected.rgb);
        document.body.style.setProperty('--accent-primary', selected.primary);
        document.body.style.setProperty('--accent-secondary', selected.secondary);
        document.body.style.setProperty('--accent-primary-rgb', selected.rgb);
    }

    // Export applyAccentColor to window so preferences modal can use it
    window.applyAccentColor = applyAccentColor;

    function toggleTheme() {
        console.log('Toggle theme clicked'); // Debug log
        const currentTheme = document.body.getAttribute('data-theme') || 'light';
        console.log('Current theme:', currentTheme); // Debug log
        const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
        console.log('New theme:', newTheme); // Debug log
        setTheme(newTheme);
    }

    function setTheme(theme) {
        console.log('Setting theme to:', theme); // Debug log
        if (theme === 'light') {
            document.body.removeAttribute('data-theme');
            if (themeIcon) {
                themeIcon.className = 'fas fa-moon';
            }
            console.log('Switched to light mode'); // Debug log
        } else {
            document.body.setAttribute('data-theme', 'dark');
            if (themeIcon) {
                themeIcon.className = 'fas fa-sun';
            }
            console.log('Switched to dark mode'); // Debug log
        }
        localStorage.setItem('theme', theme);
    }

    // Make functions globally accessible
    window.showDownloadModal = showDownloadModal;
    window.showLocalFiles = showLocalFiles;
    window.showHomeContent = showHomeContent;
    window.toggleFolderIcon = toggleFolderIcon;
    window.showSubscriptionsPanel = showSubscriptionsPanel;

    // ===== Plex Watchlist Integration =====
    const plexBtn = document.getElementById('plex-btn');
    const plexModal = document.getElementById('plex-modal');
    const closePlexModal = document.getElementById('close-plex-modal');

    if (plexBtn && plexModal) {
        const plexLoading = document.getElementById('plex-loading');
        const plexError = document.getElementById('plex-error');
        const plexErrorMessage = document.getElementById('plex-error-message');
        const plexEmpty = document.getElementById('plex-empty');
        const plexWatchlist = document.getElementById('plex-watchlist');
        const plexSearchResults = document.getElementById('plex-search-results');
        const plexSearchLoading = document.getElementById('plex-search-loading');
        const plexSearchGrid = document.getElementById('plex-search-grid');
        const plexSearchTitle = document.getElementById('plex-search-title');
        const plexBackBtn = document.getElementById('plex-back-btn');

        plexBtn.addEventListener('click', () => {
            plexModal.style.display = 'flex';
            loadPlexWatchlist();
        });

        closePlexModal.addEventListener('click', () => {
            plexModal.style.display = 'none';
        });

        plexModal.addEventListener('click', (e) => {
            if (e.target === plexModal) plexModal.style.display = 'none';
        });

        if (plexBackBtn) {
            plexBackBtn.addEventListener('click', () => {
                plexSearchResults.style.display = 'none';
                plexWatchlist.style.display = 'block';
            });
        }

        function loadPlexWatchlist() {
            // Reset state
            plexLoading.style.display = 'flex';
            plexError.style.display = 'none';
            plexEmpty.style.display = 'none';
            plexWatchlist.style.display = 'none';
            plexSearchResults.style.display = 'none';

            fetch('/api/plex/watchlist')
                .then(response => response.json())
                .then(data => {
                    plexLoading.style.display = 'none';

                    if (!data.success) {
                        plexError.style.display = 'block';
                        plexErrorMessage.textContent = data.error || 'Failed to load watchlist';
                        return;
                    }

                    const items = data.items || [];
                    if (items.length === 0) {
                        plexEmpty.style.display = 'block';
                        return;
                    }

                    renderPlexWatchlist(items);
                    plexWatchlist.style.display = 'block';
                })
                .catch(error => {
                    plexLoading.style.display = 'none';
                    plexError.style.display = 'block';
                    plexErrorMessage.textContent = 'Failed to connect to Plex: ' + error.message;
                });
        }

        function renderPlexWatchlist(items) {
            plexWatchlist.innerHTML = '';

            items.forEach(item => {
                const el = document.createElement('div');
                el.className = 'plex-watchlist-item';

                let thumbUrl = '';
                if (item.thumb) {
                    if (item.thumb.startsWith('http')) {
                        thumbUrl = item.thumb;
                    } else if (item.thumb.startsWith('/')) {
                        thumbUrl = `https://metadata-static.plex.tv${item.thumb}`;
                    } else {
                        thumbUrl = item.thumb;
                    }
                }

                const typeLabel = item.type === 'movie' ? 'Film' : item.type === 'show' ? 'Serie' : item.type;
                const yearText = item.year ? ` (${item.year})` : '';

                el.innerHTML = `
                    ${thumbUrl ? `<img class="plex-watchlist-item-thumb" src="${thumbUrl}" alt="" onerror="this.style.display='none'">` : '<div class="plex-watchlist-item-thumb"></div>'}
                    <div class="plex-watchlist-item-info">
                        <div class="plex-watchlist-item-title">${escapeHtml(item.title)}</div>
                        <div class="plex-watchlist-item-meta">${typeLabel}${yearText}</div>
                    </div>
                    <div class="plex-watchlist-item-arrow"><i class="fas fa-chevron-right"></i></div>
                `;

                el.addEventListener('click', () => {
                    searchPlexTitle(item.title);
                });

                plexWatchlist.appendChild(el);
            });
        }

        function searchPlexTitle(title) {
            // Switch to search results view
            plexWatchlist.style.display = 'none';
            plexSearchResults.style.display = 'block';
            plexSearchTitle.textContent = `Results for "${title}"`;
            plexSearchGrid.innerHTML = '';
            plexSearchLoading.style.display = 'flex';

            fetch('/api/plex/search-and-download', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ title: title })
            })
            .then(response => response.json())
            .then(data => {
                plexSearchLoading.style.display = 'none';

                if (!data.success) {
                    plexSearchGrid.innerHTML = `<div class="plex-no-results"><i class="fas fa-search"></i>Search failed: ${escapeHtml(data.error)}</div>`;
                    return;
                }

                const results = data.results || [];

                if (results.length === 0) {
                    plexSearchGrid.innerHTML = '<div class="plex-no-results"><i class="fas fa-search"></i>No results found on any site</div>';
                    return;
                }

                // If exactly one result, go directly to download modal
                if (results.length === 1) {
                    const result = results[0];
                    plexModal.style.display = 'none';
                    showDownloadModal(result.title, 'Series', result.url, result.cover);
                    // Auto-select all episodes after the modal loads
                    setTimeout(() => {
                        selectAllEpisodesAuto();
                    }, 2000);
                    return;
                }

                // Multiple results - show selection
                renderPlexSearchResults(results);
            })
            .catch(error => {
                plexSearchLoading.style.display = 'none';
                plexSearchGrid.innerHTML = `<div class="plex-no-results"><i class="fas fa-exclamation-triangle"></i>Error: ${escapeHtml(error.message)}</div>`;
            });
        }

        function renderPlexSearchResults(results) {
            plexSearchGrid.innerHTML = '';

            results.forEach(result => {
                const card = document.createElement('div');
                card.className = 'plex-search-card';

                let coverStyle = '';
                if (result.cover) {
                    let coverUrl = result.cover;
                    if (!coverUrl.startsWith('http')) {
                        if (coverUrl.startsWith('//')) {
                            coverUrl = 'https:' + coverUrl;
                        } else if (coverUrl.startsWith('/')) {
                            let baseUrl = 'https://aniworld.to';
                            if (result.site === 's.to') baseUrl = 'https://s.to';
                            coverUrl = baseUrl + coverUrl;
                        }
                    }
                    coverUrl = coverUrl.replace("150x225", "220x330");
                    coverStyle = `background-image: url('${coverUrl}')`;
                }

                card.innerHTML = `
                    <div class="plex-search-card-bg" style="${coverStyle}"></div>
                    <div class="plex-search-card-content">
                        <div class="plex-search-card-title">${escapeHtml(result.title)}</div>
                        <div class="plex-search-card-site">${escapeHtml(result.site)}</div>
                    </div>
                `;

                card.addEventListener('click', () => {
                    plexModal.style.display = 'none';
                    showDownloadModal(result.title, 'Series', result.url, result.cover);
                    // Auto-select all episodes after the modal loads
                    setTimeout(() => {
                        selectAllEpisodesAuto();
                    }, 2000);
                });

                plexSearchGrid.appendChild(card);
            });
        }

        function selectAllEpisodesAuto() {
            // Select all episode checkboxes in the download modal
            const checkboxes = document.querySelectorAll('#episode-tree .episode-checkbox');
            checkboxes.forEach(cb => {
                if (!cb.checked) {
                    cb.checked = true;
                    cb.dispatchEvent(new Event('change', { bubbles: true }));
                }
            });
            // Also check all season header checkboxes
            const seasonCheckboxes = document.querySelectorAll('#episode-tree thead input[type="checkbox"]');
            seasonCheckboxes.forEach(cb => {
                cb.checked = true;
            });
        }
    }
});

// Show notification function
function showNotification(message, type = 'info') {
    // Create notification element
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.textContent = message;

    // Style the notification
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        padding: 12px 20px;
        border-radius: 6px;
        color: white;
        font-weight: 500;
        z-index: 1000;
        animation: slideIn 0.3s ease-out;
        max-width: 300px;
        word-wrap: break-word;
    `;

    // Set background color based on type
    switch(type) {
        case 'success':
            notification.style.background = '#48bb78';
            break;
        case 'error':
            notification.style.background = '#f56565';
            break;
        case 'warning':
            notification.style.background = '#ed8936';
            notification.style.maxWidth = '380px';
            break;
        default:
            notification.style.background = '#4299e1';
    }

    // Add to page
    document.body.appendChild(notification);

    // Longer messages stay visible longer (min 3s, +50ms per extra char over 60)
    const delay = Math.max(3000, 3000 + (message.length - 60) * 50);
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease-in';
        setTimeout(() => {
            if (notification.parentNode) {
                notification.parentNode.removeChild(notification);
            }
        }, 300);
    }, delay);
}

// Expose showNotification as window.showMessage for use in included templates
window.showMessage = showNotification;

// Show info modal function
function showInfoModal(data) {
    // Create modal overlay
    const overlay = document.createElement('div');
    overlay.style.cssText = `
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: rgba(0, 0, 0, 0.5);
        z-index: 1001;
        display: flex;
        justify-content: center;
        align-items: center;
        animation: fadeIn 0.3s ease-out;
    `;

    // Create modal content
    const modal = document.createElement('div');
    modal.style.cssText = `
        background: white;
        border-radius: 12px;
        padding: 2rem;
        max-width: 500px;
        width: 90%;
        max-height: 80vh;
        overflow-y: auto;
        box-shadow: 0 20px 40px rgba(0, 0, 0, 0.2);
        animation: scaleIn 0.3s ease-out;
    `;

    modal.innerHTML = `
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem;">
            <h2 style="color: #4a5568; margin: 0;">Application Info</h2>
            <button id="close-modal" style="background: none; border: none; font-size: 1.5rem; cursor: pointer; color: #718096;">&times;</button>
        </div>
        <div style="color: #718096;">
            <p><strong>Version:</strong> ${data.version || 'N/A'}</p>
            <p><strong>Status:</strong> ${data.status || 'Running'}</p>
            <p><strong>Uptime:</strong> ${data.uptime || 'N/A'}</p>
            <p><strong>Mode:</strong> Web Interface</p>
        </div>
    `;

    overlay.appendChild(modal);
    document.body.appendChild(overlay);

    // Close modal functionality
    const closeBtn = modal.querySelector('#close-modal');
    const closeModal = () => {
        overlay.style.animation = 'fadeOut 0.3s ease-in';
        setTimeout(() => {
            if (overlay.parentNode) {
                overlay.parentNode.removeChild(overlay);
            }
        }, 300);
    };

    closeBtn.addEventListener('click', closeModal);
    overlay.addEventListener('click', (e) => {
        if (e.target === overlay) {
            closeModal();
        }
    });
}

// Add CSS animations
const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from {
            transform: translateX(100%);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }

    @keyframes slideOut {
        from {
            transform: translateX(0);
            opacity: 1;
        }
        to {
            transform: translateX(100%);
            opacity: 0;
        }
    }

    @keyframes fadeIn {
        from {
            opacity: 0;
        }
        to {
            opacity: 1;
        }
    }

    @keyframes fadeOut {
        from {
            opacity: 1;
        }
        to {
            opacity: 0;
        }
    }

    @keyframes scaleIn {
        from {
            transform: scale(0.8);
            opacity: 0;
        }
        to {
            transform: scale(1);
            opacity: 1;
        }
    }
`;
document.head.appendChild(style);

// ========================================
// File Browser on Index + File Modal + Cast Modal
// ========================================

(function() {
    // Local files section elements
    const fileBrowserBtn = document.getElementById('file-browser-btn');
    const localFilesSection = document.getElementById('local-files');
    const localFilesLoading = document.getElementById('local-files-loading');
    const localFilesContent = document.getElementById('local-files-content');
    const localFilesEmpty = document.getElementById('local-files-empty');
    const localFilesSeriesSection = document.getElementById('local-files-series-section');
    const localFilesSeriesGrid = document.getElementById('local-files-series-grid');
    const localFilesMoviesSection = document.getElementById('local-files-movies-section');
    const localFilesMoviesGrid = document.getElementById('local-files-movies-grid');
    const localFilesUnsortedSection = document.getElementById('local-files-unsorted-section');
    const localFilesUnsortedGrid = document.getElementById('local-files-unsorted-grid');
    const localFilesBackBtn = document.getElementById('local-files-back-btn');
    const localFilesRefreshBtn = document.getElementById('local-files-refresh-btn');

    // Cast modal elements
    const castModal = document.getElementById('cast-modal');
    const closeCastModalBtn = document.getElementById('close-cast-modal');
    const castModalScanBtn = document.getElementById('cast-modal-scan-btn');
    const castModalDevicesLoading = document.getElementById('cast-modal-devices-loading');
    const castModalDevicesList = document.getElementById('cast-modal-devices-list');
    const castModalSelectedDevice = document.getElementById('cast-modal-selected-device');
    const castModalSelectedDeviceName = document.getElementById('cast-modal-selected-device-name');
    const castModalChangeDeviceBtn = document.getElementById('cast-modal-change-device-btn');
    const castModalControls = document.getElementById('cast-modal-controls');
    const castModalStatus = document.getElementById('cast-modal-status');
    const castModalProgressFill = document.getElementById('cast-modal-progress-fill');
    const castModalCurrentTime = document.getElementById('cast-modal-current-time');
    const castModalDuration = document.getElementById('cast-modal-duration');
    const castModalPlayPauseBtn = document.getElementById('cast-modal-play-pause-btn');
    const castModalStopBtn = document.getElementById('cast-modal-stop-btn');
    const castModalRewindBtn = document.getElementById('cast-modal-rewind-btn');
    const castModalForwardBtn = document.getElementById('cast-modal-forward-btn');
    const castModalVolumeSlider = document.getElementById('cast-modal-volume-slider');
    const castModalProgressBar = document.getElementById('cast-modal-progress-bar');
    const castModalVolumeIcon = document.getElementById('cast-modal-volume-icon');
    const castModalVolumeValue = document.getElementById('cast-modal-volume-value');
    const castModalNowPlayingFile = document.getElementById('cast-modal-now-playing-file');

    // State
    let watchProgress = {};
    let currentCastDevice = null;
    let currentCastFile = null;
    let castStatusInterval = null;
    let castDurationValue = 0;
    let castStartTime = 0;
    let lastSavedCastTime = 0;
    let localshown = false;
    let subshown = false;

    // ---- Subscriptions Button ----
    const subscriptionsBtn = document.getElementById('subscriptions-btn');
    const subscriptionsBackBtn = document.getElementById('subscriptions-back-btn');
    const subscriptionsRefreshBtn = document.getElementById('subscriptions-refresh-btn');

    if (subscriptionsBtn) {
        subscriptionsBtn.addEventListener('click', () => {
            if (!subshown) {
                subshown = true;
                localshown = false;
                window.showSubscriptionsPanel();
                loadSubscriptionsPanel();
            } else {
                subshown = false;
                window.showHomeContent();
            }
        });
    }

    if (subscriptionsBackBtn) {
        subscriptionsBackBtn.addEventListener('click', () => {
            subshown = false;
            window.showHomeContent();
        });
    }

    if (subscriptionsRefreshBtn) {
        subscriptionsRefreshBtn.addEventListener('click', () => {
            fetch('/api/subscriptions/check', { method: 'POST' })
                .then(r => r.json())
                .then(() => {
                    showNotification('Checking for new episodes...', 'info');
                    setTimeout(() => loadSubscriptionsPanel(), 3000);
                })
                .catch(() => showNotification('Check failed', 'error'));
        });
    }

    // ---- File Browser Button -> show local-files on index ----
    if (fileBrowserBtn) {
        fileBrowserBtn.addEventListener('click', () => {
            window.toggleFolderIcon();
            if (!localshown) {
                window.showLocalFiles();
                localshown = true;
                loadLocalFiles()
            }
            else {
                window.showHomeContent();
                localshown = false;
            }
            ;
        });
    }

    if (localFilesBackBtn) {
        localFilesBackBtn.addEventListener('click', () => {
            window.showHomeContent();
            window.toggleFolderIcon();
            localshown = false;
        });
    }

    if (localFilesRefreshBtn) {
        localFilesRefreshBtn.addEventListener('click', () => {
            loadLocalFiles();
        });
    }

    // ---- Cast Modal events ----
    if (closeCastModalBtn) {
        closeCastModalBtn.addEventListener('click', closeCastModal);
    }
    if (castModal) {
        castModal.addEventListener('click', (e) => {
            if (e.target === castModal) closeCastModal();
        });
    }
    if (castModalScanBtn) {
        castModalScanBtn.addEventListener('click', scanChromecastDevices);
    }
    if (castModalChangeDeviceBtn) {
        castModalChangeDeviceBtn.addEventListener('click', changeDevice);
    }
    if (castModalPlayPauseBtn) {
        castModalPlayPauseBtn.addEventListener('click', toggleCastPlayPause);
    }
    if (castModalStopBtn) {
        castModalStopBtn.addEventListener('click', stopCasting);
    }
    if (castModalRewindBtn) {
        castModalRewindBtn.addEventListener('click', () => castControl('rewind'));
    }
    if (castModalForwardBtn) {
        castModalForwardBtn.addEventListener('click', () => castControl('forward'));
    }
    if (castModalVolumeSlider) {
        castModalVolumeSlider.addEventListener('input', (e) => {
            const value = parseInt(e.target.value);
            castControl('volume', value);
            updateVolumeDisplay(value);
        });
    }
    if (castModalProgressBar) {
        castModalProgressBar.addEventListener('click', (e) => {
            if (castDurationValue > 0) {
                const rect = castModalProgressBar.getBoundingClientRect();
                const percentage = (e.clientX - rect.left) / rect.width;
                const seekTime = Math.floor(percentage * castDurationValue);
                castControl('seek', seekTime);
            }
        });
    }

    // ========================================
    // Local Files (card view on index)
    // ========================================

    function loadLocalFiles() {
        localFilesLoading.style.display = 'block';
        localFilesContent.style.display = 'none';
        localFilesEmpty.style.display = 'none';

        fetch('/api/files')
            .then(r => r.json())
            .then(data => {
                if (data.success) {
                    renderLocalFilesGrid(data.series || [], data.movies || [], data.files || []);
                } else {
                    showNotification(data.error || 'Failed to load files', 'error');
                }
            })
            .catch(error => {
                console.error('Failed to load local files:', error);
                showNotification('Failed to load files', 'error');
            })
            .finally(() => {
                localFilesLoading.style.display = 'none';
            });
    }

    function renderLocalFilesGrid(series, movies, files) {
        const hasContent = series.length > 0 || movies.length > 0 || files.length > 0;

        if (!hasContent) {
            localFilesEmpty.style.display = 'block';
            localFilesContent.style.display = 'none';
            return;
        }

        const defaultCover = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjMwMCIgdmlld0JveD0iMCAwIDIwMCAzMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMzAwIiBmaWxsPSIjMzMzIi8+CjxwYXRoIGQ9Ik0xMDAgMTUwTDEyMCAxNzBMMTAwIDE5MFY3MGwyMCAyMEwxMDAgMTEwVjE1MFoiIGZpbGw9IiM2NjYiLz4KPC9zdmc+';

        function makeFolderCard(folder, onClick) {
            const card = document.createElement('div');
            card.className = 'home-anime-card';
            const coverUrl = folder.local_cover || folder.cover || defaultCover;
            card.innerHTML = `
                <div class="home-anime-cover">
                    <img src="${coverUrl}" alt="${escapeHtml(folder.name)}" loading="lazy"
                         onerror="this.src='${defaultCover}'">
                    <span class="video-count-badge">${folder.video_count} video${folder.video_count !== 1 ? 's' : ''}</span>
                </div>
                <div class="home-anime-title" title="${escapeHtml(folder.name)}">
                    ${escapeHtml(folder.name)}
                </div>
            `;
            card.addEventListener('click', onClick);
            return card;
        }

        // Series section
        localFilesSeriesGrid.innerHTML = '';
        if (series.length > 0) {
            series.forEach(folder => {
                localFilesSeriesGrid.appendChild(makeFolderCard(folder, () => showDownloadModal(folder.name, null, folder.url || null, folder.local_cover || folder.cover || null, folder.path)));
            });
            localFilesSeriesSection.style.display = 'block';
        } else {
            localFilesSeriesSection.style.display = 'none';
        }

        // Movies section — each movie file as its own card
        localFilesMoviesGrid.innerHTML = '';
        if (movies.length > 0) {
            movies.forEach(file => {
                const card = document.createElement('div');
                card.className = 'home-anime-card';
                const coverUrl = file.local_cover || file.cover || defaultCover;
                card.innerHTML = `
                    <div class="home-anime-cover">
                        <img src="${coverUrl}" alt="${escapeHtml(file.name)}" loading="lazy"
                             onerror="this.src='${defaultCover}'">
                    </div>
                    <div class="home-anime-title" title="${escapeHtml(file.name)}">
                        ${escapeHtml(file.name.replace(/\.[^.]+$/, ''))}
                    </div>
                `;
                card.addEventListener('click', () => streamFile(file));
                localFilesMoviesGrid.appendChild(card);
            });
            localFilesMoviesSection.style.display = 'block';
        } else {
            localFilesMoviesSection.style.display = 'none';
        }

        // Unsorted (loose files at download root)
        localFilesUnsortedGrid.innerHTML = '';
        if (files.length > 0) {
            const card = document.createElement('div');
            card.className = 'home-anime-card';
            card.innerHTML = `
                <div class="home-anime-cover">
                    <img src="${defaultCover}" alt="Unsorted Files" loading="lazy">
                    <span class="video-count-badge">${files.length} video${files.length !== 1 ? 's' : ''}</span>
                </div>
                <div class="home-anime-title" title="Unsorted Files">Unsorted Files</div>
            `;
            card.style.cursor = 'default';
            localFilesUnsortedGrid.appendChild(card);
            localFilesUnsortedSection.style.display = 'block';
        } else {
            localFilesUnsortedSection.style.display = 'none';
        }

        localFilesContent.style.display = 'block';
    }

    // ========================================
    // Stream file (video player modal)
    // ========================================

    function streamFile(file, startTime = 0) {
        const streamUrl = `/api/files/stream/${encodeURIComponent(file.path)}`;

        const videoModal = document.createElement('div');
        videoModal.className = 'modal-overlay';
        videoModal.id = 'video-player-modal';
        videoModal.innerHTML = `
            <div class="modal-content video-player-modal-content">
                <div class="modal-header">
                    <h3><i class="fas fa-play-circle"></i> ${escapeHtml(file.name)}</h3>
                    <button class="close-btn" id="close-video-player">&times;</button>
                </div>
                <div class="modal-body">
                    <div class="video-player-container">
                        <video controls autoplay>
                            <source src="${streamUrl}" type="video/mp4">
                            Your browser does not support the video tag.
                        </video>
                    </div>
                </div>
            </div>
        `;

        document.body.appendChild(videoModal);
        videoModal.style.display = 'flex';

        const video = videoModal.querySelector('video');
        let progressSaveInterval = null;

        video.addEventListener('loadedmetadata', () => {
            if (startTime > 0) {
                video.currentTime = startTime;
            }
        });

        video.addEventListener('play', () => {
            progressSaveInterval = setInterval(() => {
                saveWatchProgress(file.path, video.currentTime, video.duration);
            }, 5000);
        });

        video.addEventListener('pause', () => {
            if (progressSaveInterval) {
                clearInterval(progressSaveInterval);
                progressSaveInterval = null;
            }
            saveWatchProgress(file.path, video.currentTime, video.duration);
        });

        const closeModal = () => {
            if (progressSaveInterval) clearInterval(progressSaveInterval);
            if (video.currentTime > 0) {
                saveWatchProgress(file.path, video.currentTime, video.duration);
            }
            video.pause();
            videoModal.remove();
        };

        videoModal.querySelector('#close-video-player').addEventListener('click', closeModal);
        videoModal.addEventListener('click', (e) => {
            if (e.target === videoModal) closeModal();
        });
    }

    function saveWatchProgress(filePath, currentTime, duration) {
        fetch('/api/watch-progress', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ file: filePath, current_time: currentTime, duration: duration })
        }).catch(error => {
            console.error('Failed to save watch progress:', error);
        });
    }

    // ========================================
    // Cast Modal
    // ========================================

    // File that triggered the cast modal
    let pendingCastFile = null;

    function openCastModalForFile(file) {
        pendingCastFile = file;
        castModal.style.display = 'flex';

        // If device already selected, show it and auto-cast
        if (currentCastDevice) {
            castModalDevicesList.style.display = 'none';
            castModalSelectedDevice.style.display = 'flex';
            castModalSelectedDeviceName.textContent = currentCastDevice.name;

            // Auto-cast the file
            castFile(file, 0);
        } else {
            castModalDevicesList.style.display = 'block';
            castModalSelectedDevice.style.display = 'none';
        }

        // Show controls if already casting
        if (currentCastFile) {
            castModalControls.style.display = 'block';
        }
    }

    function closeCastModal() {
        castModal.style.display = 'none';
        // Don't reset device - keep casting in background
    }

    function scanChromecastDevices() {
        castModalDevicesLoading.style.display = 'flex';
        castModalDevicesList.innerHTML = '';
        castModalScanBtn.disabled = true;

        fetch('/api/chromecast/discover')
            .then(response => response.json())
            .then(data => {
                if (data.success && data.devices.length > 0) {
                    renderDeviceList(data.devices);
                } else if (data.error) {
                    castModalDevicesList.innerHTML = `<p class="cast-devices-empty">${escapeHtml(data.error)}</p>`;
                } else {
                    castModalDevicesList.innerHTML = '<p class="cast-devices-empty">No Chromecast devices found</p>';
                }
            })
            .catch(error => {
                console.error('Failed to scan devices:', error);
                castModalDevicesList.innerHTML = '<p class="cast-devices-empty">Failed to scan for devices</p>';
            })
            .finally(() => {
                castModalDevicesLoading.style.display = 'none';
                castModalScanBtn.disabled = false;
            });
    }

    function renderDeviceList(devices) {
        castModalDevicesList.innerHTML = '';

        devices.forEach(device => {
            const deviceItem = document.createElement('div');
            deviceItem.className = 'cast-device-item';
            deviceItem.innerHTML = `
                <div class="cast-device-icon">
                    <i class="fas fa-tv"></i>
                </div>
                <div class="cast-device-info">
                    <div class="cast-device-name">${escapeHtml(device.name)}</div>
                    <div class="cast-device-model">${escapeHtml(device.model)}</div>
                </div>
                <button class="cast-device-select-btn">Select</button>
            `;

            deviceItem.querySelector('.cast-device-select-btn').addEventListener('click', () => {
                selectDevice(device);
            });

            castModalDevicesList.appendChild(deviceItem);
        });
    }

    function selectDevice(device) {
        currentCastDevice = device;
        castModalDevicesList.style.display = 'none';
        castModalSelectedDevice.style.display = 'flex';
        castModalSelectedDeviceName.textContent = device.name;

        // If we had a pending file to cast, cast it now
        if (pendingCastFile) {
            castFile(pendingCastFile, 0);
            pendingCastFile = null;
        }
    }

    function changeDevice() {
        castModalDevicesList.style.display = 'block';
        castModalSelectedDevice.style.display = 'none';
        scanChromecastDevices();
    }

    function castFile(file, startTime = 0) {
        if (!currentCastDevice) {
            showNotification('No device selected', 'error');
            return;
        }

        currentCastFile = file;
        castStartTime = startTime;

        const startMsg = startTime > 0 ? ` (resuming from ${formatTime(startTime)})` : '';
        showNotification(`Casting "${file.name}" to ${currentCastDevice.name}${startMsg}...`, 'info');

        fetch('/api/chromecast/cast', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                device_uuid: currentCastDevice.uuid,
                file_path: file.path
            })
        })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                showNotification(`Now casting to ${currentCastDevice.name}`, 'success');

                castModalControls.style.display = 'block';
                castModalStatus.textContent = `Casting to ${currentCastDevice.name}`;
                castModalNowPlayingFile.textContent = file.name;

                if (startTime > 0) {
                    setTimeout(() => castControl('seek', startTime), 2000);
                }

                startCastStatusPolling();
            } else {
                showNotification(data.error || 'Failed to cast', 'error');
            }
        })
        .catch(error => {
            console.error('Cast error:', error);
            showNotification('Failed to cast', 'error');
        });
    }

    function startCastStatusPolling() {
        if (castStatusInterval) clearInterval(castStatusInterval);
        castStatusInterval = setInterval(updateCastStatus, 1000);
        updateCastStatus();
    }

    function updateCastStatus() {
        if (!currentCastDevice) return;

        fetch(`/api/chromecast/status?device_uuid=${currentCastDevice.uuid}`)
            .then(response => response.json())
            .then(data => {
                if (data.success && data.status) {
                    const status = data.status;
                    castDurationValue = status.duration || 0;

                    if (status.duration > 0) {
                        const progress = (status.current_time / status.duration) * 100;
                        castModalProgressFill.style.width = `${progress}%`;
                    }

                    castModalCurrentTime.textContent = formatTime(status.current_time);
                    castModalDuration.textContent = formatTime(status.duration);

                    const icon = castModalPlayPauseBtn.querySelector('i');
                    icon.className = status.is_playing ? 'fas fa-pause' : 'fas fa-play';

                    if (document.activeElement !== castModalVolumeSlider) {
                        castModalVolumeSlider.value = status.volume;
                        updateVolumeDisplay(status.volume);
                    }

                    if (currentCastFile && status.current_time > 0 && status.duration > 0) {
                        if (Math.abs(status.current_time - lastSavedCastTime) >= 10) {
                            lastSavedCastTime = status.current_time;
                            saveWatchProgress(currentCastFile.path, status.current_time, status.duration);
                        }
                    }
                }
            })
            .catch(error => {
                console.error('Failed to get cast status:', error);
            });
    }

    function updateVolumeDisplay(value) {
        if (castModalVolumeValue) castModalVolumeValue.textContent = `${value}%`;
        if (castModalVolumeIcon) {
            if (value === 0) castModalVolumeIcon.className = 'fas fa-volume-mute';
            else if (value < 50) castModalVolumeIcon.className = 'fas fa-volume-down';
            else castModalVolumeIcon.className = 'fas fa-volume-up';
        }
    }

    function toggleCastPlayPause() {
        if (!currentCastDevice) return;
        const icon = castModalPlayPauseBtn.querySelector('i');
        const action = icon.className.includes('fa-play') ? 'play' : 'pause';
        castControl(action);
    }

    function stopCasting() {
        if (!currentCastDevice) return;

        if (currentCastFile && castDurationValue > 0) {
            const widthPercent = parseFloat(castModalProgressFill.style.width) || 0;
            const currentTime = (widthPercent / 100) * castDurationValue;
            if (currentTime > 0) {
                saveWatchProgress(currentCastFile.path, currentTime, castDurationValue);
            }
        }

        castControl('stop');

        castModalControls.style.display = 'none';
        castModalStatus.textContent = 'Not casting';
        castModalProgressFill.style.width = '0%';
        castModalCurrentTime.textContent = '0:00';
        castModalDuration.textContent = '0:00';

        currentCastFile = null;
        castDurationValue = 0;
        lastSavedCastTime = 0;

        if (castStatusInterval) {
            clearInterval(castStatusInterval);
            castStatusInterval = null;
        }

        showNotification('Stopped casting', 'info');
    }

    function castControl(action, value = null) {
        if (!currentCastDevice) return;

        const body = { device_uuid: currentCastDevice.uuid, action: action };
        if (value !== null) body.value = value;

        fetch('/api/chromecast/control', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        })
        .then(response => response.json())
        .then(data => {
            if (!data.success) console.error('Cast control error:', data.error);
        })
        .catch(error => {
            console.error('Cast control error:', error);
        });
    }

    // ========================================
    // Utility functions
    // ========================================

    function formatTime(seconds) {
        if (!seconds || isNaN(seconds)) return '0:00';
        const mins = Math.floor(seconds / 60);
        const secs = Math.floor(seconds % 60);
        return `${mins}:${secs.toString().padStart(2, '0')}`;
    }

    // ========================================
    // Continue Watching Section
    // ========================================

    function loadContinueWatching() {
        const section = document.getElementById('continue-watching-section');
        const grid = document.getElementById('continue-watching-grid');
        if (!section || !grid) return;

        Promise.all([
            fetch('/api/watch-progress').then(r => r.json()),
            fetch('/api/files').then(r => r.json())
        ]).then(([progressData, filesData]) => {
            if (!progressData.success) return;
            const progress = progressData.progress || {};

            // Filter to in-progress files (5% < progress < 95%)
            const inProgress = Object.entries(progress)
                .filter(([, p]) => p.percentage > 5 && p.percentage < 95)
                .sort((a, b) => new Date(b[1].last_watched) - new Date(a[1].last_watched))
                .slice(0, 10);

            if (inProgress.length === 0) {
                section.style.display = 'none';
                return;
            }

            // Build a flat file map for path lookup
            const fileMap = {};
            // Build a folder cover map: normalized folder path -> cover URL
            const folderCoverMap = {};
            if (filesData.success) {
                (filesData.files || []).forEach(f => { fileMap[f.path] = f; });
                (filesData.movies || []).forEach(f => { fileMap[f.path] = f; });
                (filesData.series || []).forEach(folder => {
                    if (folder.files) folder.files.forEach(f => { fileMap[f.path] = f; });
                    const cover = folder.local_cover || folder.cover || '';
                    if (cover) folderCoverMap[folder.path.replace(/\\/g, '/')] = cover;
                });
            }

            grid.innerHTML = '';
            const defaultCover = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjMwMCIgdmlld0JveD0iMCAwIDIwMCAzMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMzAwIiBmaWxsPSIjMzMzIi8+PHRleHQgeD0iMTAwIiB5PSIxNTUiIGZpbGw9IiM2NjYiIHRleHQtYW5jaG9yPSJtaWRkbGUiIGZvbnQtc2l6ZT0iMjQiPuKWtjwvdGV4dD48L3N2Zz4=';

            inProgress.forEach(([filePath, prog]) => {
                const fileName = filePath.split('/').pop().split('\\').pop();
                // Look up folder cover by walking up the directory tree
                // (handles season subfolders: Fallout/Season 1/ep.mkv → finds cover under Fallout)
                const normalizedPath = filePath.replace(/\\/g, '/');
                let parentPath = normalizedPath.split('/').slice(0, -1).join('/');
                const seriesTitle = parentPath.split('/')[0] || '';
                let cardCover = defaultCover;
                let searchPath = parentPath;
                while (searchPath) {
                    if (folderCoverMap[searchPath]) {
                        cardCover = folderCoverMap[searchPath];
                        break;
                    }
                    const lastSlash = searchPath.lastIndexOf('/');
                    if (lastSlash === -1) break;
                    searchPath = searchPath.substring(0, lastSlash);
                }
                const card = document.createElement('div');
                card.className = 'cw-card';
                card.innerHTML = `
                    <img src="${cardCover}" alt="${escapeHtml(fileName)}" loading="lazy"
                         onerror="this.onerror=null;this.src='${defaultCover}'">
                    <div class="cw-play-overlay"><i class="fas fa-redo"></i></div>
                    ${seriesTitle ? `<div class="cw-card-series">${escapeHtml(seriesTitle)}</div>` : ''}
                    <div class="cw-card-info">
                        <div class="cw-card-title" title="${escapeHtml(fileName)}">${escapeHtml(fileName)}</div>
                        <div class="cw-card-progress">
                            <div class="cw-card-progress-fill" style="width: ${Math.round(prog.percentage)}%"></div>
                        </div>
                    </div>
                `;
                card.title = `Resume from ${Math.round(prog.percentage)}%`;
                card.addEventListener('click', () => {
                    // Build a minimal file object for streamFile
                    const fileObj = fileMap[filePath] || { path: filePath, name: fileName };
                    streamFile(fileObj, prog.current_time);
                });
                grid.appendChild(card);
            });

            section.style.display = 'block';
        }).catch(err => {
            console.error('Failed to load continue watching:', err);
        });
    }

    // ========================================
    // Subscriptions Panel
    // ========================================

    const subscriptionBadge = document.getElementById('subscription-badge');

    function updateSubscriptionBadge(count) {
        if (!subscriptionBadge) return;
        if (count > 0) {
            subscriptionBadge.textContent = count > 9 ? '9+' : count;
            subscriptionBadge.style.display = 'flex';
        } else {
            subscriptionBadge.style.display = 'none';
        }
    }

    function loadSubscriptionsPanel() {
        const loading = document.getElementById('subscriptions-loading');
        const grid = document.getElementById('subscriptions-grid');
        const empty = document.getElementById('subscriptions-empty');
        if (!grid) return;

        if (loading) loading.style.display = 'block';
        grid.style.display = 'none';
        if (empty) empty.style.display = 'none';

        fetch('/api/subscriptions')
            .then(r => r.json())
            .then(data => {
                if (!data.success) throw new Error(data.error || 'Failed');
                const subs = data.subscriptions || [];
                const notes = data.notifications || [];

                // Show notification badge for new episodes
                const newSubIds = new Set(notes.map(n => n.sub_id));
                if (notes.length > 0) {
                    notes.forEach(n => showNotification(`${n.title}: ${n.new_count} new episode(s)!`, 'success'));
                }
                updateSubscriptionBadge(notes.length);

                if (loading) loading.style.display = 'none';

                if (subs.length === 0) {
                    if (empty) empty.style.display = 'block';
                    grid.style.display = 'none';
                    return;
                }

                grid.innerHTML = '';
                grid.style.display = 'grid';

                const defaultCover = 'data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjMwMCIgdmlld0JveD0iMCAwIDIwMCAzMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMzAwIiBmaWxsPSIjMzMzIi8+CjxwYXRoIGQ9Ik0xMDAgMTUwTDEyMCAxNzBMMTAwIDE5MFY3MGwyMCAyMEwxMDAgMTEwVjE1MFoiIGZpbGw9IiM2NjYiLz4KPC9zdmc+';

                subs.forEach(sub => {
                    const card = document.createElement('div');
                    card.className = 'home-anime-card subscription-card';
                    const hasNew = newSubIds.has(sub.id);
                    const coverUrl = sub.cover || defaultCover;

                    card.innerHTML = `
                        ${hasNew ? `<span class="sub-new-badge"><i class="fas fa-bell"></i> New</span>` : ''}
                        <div class="home-anime-cover">
                            <img src="${escapeHtml(coverUrl)}" alt="${escapeHtml(sub.title)}" loading="lazy"
                                 onerror="this.src='${defaultCover}'">
                        </div>
                        <div class="home-anime-title" title="${escapeHtml(sub.title)}">${escapeHtml(sub.title)}</div>
                        <div class="sub-info-chips">
                            ${sub.notify ? `<span class="sub-chip active"><i class="fas fa-bell"></i> Notify</span>` : ''}
                            ${sub.auto_download ? `<span class="sub-chip active"><i class="fas fa-download"></i> Auto</span>` : ''}
                            <span class="sub-chip"><i class="fas fa-film"></i> ${sub.last_episode_count} ep</span>
                        </div>
                        <div class="sub-card-overlay">
                            <button class="sub-card-btn open-btn" title="Open series"><i class="fas fa-external-link-alt"></i></button>
                            <button class="sub-card-btn settings-btn" title="Settings"><i class="fas fa-cog"></i></button>
                            <button class="sub-card-btn danger remove-btn" title="Unsubscribe"><i class="fas fa-times"></i></button>
                        </div>
                    `;

                    card.querySelector('.open-btn').addEventListener('click', (e) => {
                        e.stopPropagation();
                        const isMovie = sub.series_url.includes('movie4k');
                        const label = isMovie ? 'Movie' : 'Series';
                        window.showDownloadModal(sub.title, label, sub.series_url, sub.cover);
                        subshown = false;
                    });

                    card.querySelector('.settings-btn').addEventListener('click', (e) => {
                        e.stopPropagation();
                        openSubscriptionSettingsModal(sub);
                    });

                    card.querySelector('.remove-btn').addEventListener('click', (e) => {
                        e.stopPropagation();
                        if (!confirm(`Unsubscribe from "${sub.title}"?`)) return;
                        fetch(`/api/subscriptions/${sub.id}`, { method: 'DELETE' })
                            .then(r => r.json())
                            .then(d => {
                                if (d.success) {
                                    showNotification('Unsubscribed', 'success');
                                    loadSubscriptionsPanel();
                                } else {
                                    showNotification(d.error || 'Failed', 'error');
                                }
                            });
                    });

                    card.addEventListener('click', () => {
                        const isMovie = sub.series_url.includes('movie4k');
                        const label = isMovie ? 'Movie' : 'Series';
                        window.showDownloadModal(sub.title, label, sub.series_url, sub.cover);
                        subshown = false;
                    });

                    grid.appendChild(card);
                });
            })
            .catch(err => {
                if (loading) loading.style.display = 'none';
                showNotification('Failed to load subscriptions', 'error');
                console.error('Subscriptions error:', err);
            });
    }

    function openSubscriptionSettingsModal(sub) {
        // Build language options for this subscription
        const subLangs = sub.available_languages || [];
        const subLangButtons = subLangs.map(lang => {
            const flag = LANGUAGE_FLAGS_GLOBAL[lang];
            const isActive = lang === (sub.language || '');
            const img = flag ? `<img src="${flag}" alt="${lang}" height="24">` : lang;
            return `<button type="button" class="language-btn sub-settings-lang-btn${isActive ? ' active' : ''}" data-language="${lang}" title="${lang}">${img}</button>`;
        }).join('');

        const overlay = document.createElement('div');
        overlay.className = 'modal-overlay';
        overlay.style.display = 'flex';
        overlay.innerHTML = `
            <div class="modal-content" style="max-width: 420px;">
                <div class="modal-header download-info">
                    <strong>${escapeHtml(sub.title)}</strong>
                    <button class="close-btn" id="sub-settings-close">&times;</button>
                </div>
                <div class="modal-body">
                    <div class="subscription-options-inner">
                        <h4><i class="fas fa-star"></i> Subscription Settings</h4>
                        <label class="sub-option-row">
                            <input type="checkbox" id="sub-settings-notify" ${sub.notify ? 'checked' : ''}>
                            <span>Notify when new episodes are available</span>
                        </label>
                        <label class="sub-option-row">
                            <input type="checkbox" id="sub-settings-auto" ${sub.auto_download ? 'checked' : ''}>
                            <span>Auto-download new episodes</span>
                        </label>
                        ${subLangs.length > 0 ? `
                        <div class="sub-option-row sub-lang-row" id="sub-settings-lang-row" style="display:${sub.auto_download ? 'flex' : 'none'}">
                            <span>Auto-download language:</span>
                            <div class="language-buttons sub-lang-buttons">${subLangButtons}</div>
                        </div>` : ''}
                        <div class="sub-option-actions">
                            <button id="sub-settings-save" class="primary-btn sub-save-btn"><i class="fas fa-save"></i> Save</button>
                            <button id="sub-settings-cancel" class="secondary-btn">Cancel</button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        document.body.appendChild(overlay);

        const close = () => overlay.remove();
        overlay.querySelector('#sub-settings-close').addEventListener('click', close);
        overlay.querySelector('#sub-settings-cancel').addEventListener('click', close);
        overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

        // Language button toggle
        overlay.querySelectorAll('.sub-settings-lang-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                overlay.querySelectorAll('.sub-settings-lang-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            });
        });

        // Toggle lang row with auto-download checkbox
        const autoCheck = overlay.querySelector('#sub-settings-auto');
        const langRow = overlay.querySelector('#sub-settings-lang-row');
        if (autoCheck && langRow) {
            autoCheck.addEventListener('change', () => {
                langRow.style.display = autoCheck.checked ? 'flex' : 'none';
            });
        }

        overlay.querySelector('#sub-settings-save').addEventListener('click', () => {
            const notify = overlay.querySelector('#sub-settings-notify').checked;
            const autoDownload = overlay.querySelector('#sub-settings-auto').checked;
            const activeLangBtn = overlay.querySelector('.sub-settings-lang-btn.active');
            const language = activeLangBtn ? activeLangBtn.dataset.language : (sub.language || '');
            fetch(`/api/subscriptions/${sub.id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ notify, auto_download: autoDownload, language })
            })
            .then(r => r.json())
            .then(d => {
                if (d.success) {
                    showNotification('Settings saved', 'success');
                    close();
                    loadSubscriptionsPanel();
                } else {
                    showNotification(d.error || 'Failed', 'error');
                }
            });
        });
    }

    // --- Subscription language helpers ---

    function populateSubLanguageButtons(langs) {
        const subLangSelect = document.getElementById('sub-language-select');
        const subLangSection = document.getElementById('sub-lang-section');
        if (!subLangSelect || !subLangSection) return;

        if (!langs || langs.length === 0) { subLangSection.style.display = 'none'; return; }

        subLangSelect.innerHTML = '';
        // Default to the currently selected download language (read directly from DOM)
        const activeDownloadBtn = document.querySelector('#language-select .language-btn.active');
        const currentLang = activeDownloadBtn ? activeDownloadBtn.dataset.language : '';
        langs.forEach(lang => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'language-btn' + (lang === currentLang ? ' active' : '');
            btn.dataset.language = lang;
            btn.title = lang;
            const flagUrl = LANGUAGE_FLAGS_GLOBAL[lang] || '';
            btn.innerHTML = flagUrl ? `<img src="${flagUrl}" alt="${lang}" height="24">` : lang;
            btn.addEventListener('click', () => {
                subLangSelect.querySelectorAll('.language-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
            });
            subLangSelect.appendChild(btn);
        });
    }

    function getSubSelectedLanguage() {
        const btn = document.getElementById('sub-language-select')?.querySelector('.language-btn.active');
        return btn ? btn.dataset.language : '';
    }

    // --- Browser / PWA push notifications ---

    function _sendBrowserNotification(title, body, tag) {
        if (!('Notification' in window) || Notification.permission !== 'granted') return;
        try {
            if (navigator.serviceWorker && navigator.serviceWorker.controller) {
                navigator.serviceWorker.ready.then(reg => {
                    reg.showNotification(title, { body, icon: '/favicon.ico', tag: tag || 'anyloader', badge: '/favicon.ico' });
                }).catch(() => new Notification(title, { body, icon: '/favicon.ico', tag: tag || 'anyloader' }));
            } else {
                new Notification(title, { body, icon: '/favicon.ico', tag: tag || 'anyloader' });
            }
        } catch (e) {}
    }

    async function requestNotificationPermission() {
        if (!('Notification' in window)) {
            showNotification('Notifications are not supported in this browser', 'warning');
            return false;
        }
        if (Notification.permission === 'granted') return true;
        if (Notification.permission === 'denied') {
            showNotification('Notification permission was denied. Enable it in browser settings.', 'warning');
            return false;
        }
        const perm = await Notification.requestPermission();
        if (perm === 'granted') {
            showNotification('Browser notifications enabled!', 'success');
            _updatePushBtnUI();
            // Attempt push subscription (requires backend VAPID support)
            _subscribePush().catch(() => {});
            return true;
        }
        showNotification('Notification permission denied', 'warning');
        return false;
    }

    function _updatePushBtnUI() {
        const granted = 'Notification' in window && Notification.permission === 'granted';
        document.querySelectorAll('.push-enable-btn').forEach(btn => {
            btn.textContent = granted ? 'Notifications on' : 'Enable notifications';
            btn.classList.toggle('active', granted);
        });
    }

    async function _subscribePush() {
        if (!('serviceWorker' in navigator) || !('PushManager' in window)) return;
        try {
            const keyRes = await fetch('/api/push/vapid-key').then(r => r.json()).catch(() => null);
            if (!keyRes || !keyRes.public_key) return; // backend not configured yet
            const reg = await navigator.serviceWorker.ready;
            const existing = await reg.pushManager.getSubscription();
            if (existing) return; // already subscribed
            const sub = await reg.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: _urlBase64ToUint8Array(keyRes.public_key)
            });
            await fetch('/api/push/subscribe', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(sub.toJSON())
            });
        } catch (e) {}
    }

    function _urlBase64ToUint8Array(base64String) {
        const padding = '='.repeat((4 - base64String.length % 4) % 4);
        const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
        const raw = atob(base64);
        return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
    }

    // Wire up any push enable buttons added to the DOM
    document.addEventListener('click', e => {
        if (e.target.closest('.push-enable-btn')) requestNotificationPermission();
    });

    // Init push button state on load
    _updatePushBtnUI();

    // Poll for subscription notifications every 5 minutes
    setInterval(() => {
        fetch('/api/subscriptions/notifications')
            .then(r => r.json())
            .then(data => {
                if (data.success && data.notifications && data.notifications.length > 0) {
                    data.notifications.forEach(n => {
                        showNotification(`${n.title}: ${n.new_count} new episode(s) available!`, 'success');
                        _sendBrowserNotification(
                            `${n.title} — New episodes`,
                            `${n.new_count} new episode(s) available`,
                            `sub-${n.sub_id}`
                        );
                    });
                    updateSubscriptionBadge(data.notifications.length);
                }
            })
            .catch(() => {});
    }, 5 * 60 * 1000);

    // Export functions so the DOMContentLoaded scope can use them
    window.streamFile = streamFile;
    window.loadContinueWatching = loadContinueWatching;
    window.requestNotificationPermission = requestNotificationPermission;
    window.populateSubLanguageButtons = populateSubLanguageButtons;
    window.getSubSelectedLanguage = getSubSelectedLanguage;
})();

// ========================================
// Preferences Modal Functionality
// ========================================

(function() {
    // Find all preferences links/buttons
    const preferencesLinks = document.querySelectorAll('a[href*="preferences"], .dropdown-item[href*="preferences"]');

    // Show preferences modal (modal is already embedded in page)
    function showPreferencesModal() {
        const modal = document.getElementById('preferences-modal-overlay');
        if (modal) {
            console.log('Showing preferences modal');
            modal.style.display = 'flex';
        } else {
            console.error('Preferences modal not found in DOM');
        }
    }

    // Add click handlers to all preferences links
    preferencesLinks.forEach(link => {
        link.addEventListener('click', (e) => {
            e.preventDefault();
            showPreferencesModal();
        });
    });

    // Also check for preferences button by title
    const preferencesBtn = document.querySelector('[title="Preferences"]');
    if (preferencesBtn) {
        preferencesBtn.addEventListener('click', (e) => {
            e.preventDefault();
            showPreferencesModal();
        });
    }

    // Directory browser — delegated so it works regardless of when the modal HTML is parsed
    let dirBrowserTargetInput = null;

    async function dirBrowserLoad(path) {
        const overlay = document.getElementById('dir-browser-overlay');
        const list = document.getElementById('dir-browser-list');
        const currentPathEl = document.getElementById('dir-browser-current-path');
        if (!overlay || !list) return;

        list.innerHTML = '<div style="padding:1rem;text-align:center;color:var(--text-tertiary);"><i class="fas fa-spinner fa-spin"></i> Loading...</div>';

        try {
            const response = await fetch('/api/browse-folder', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path })
            });
            if (!response.ok) { showNotification('Server error: ' + response.status, 'error'); return; }
            const data = await response.json();
            if (!data.success) { showNotification(data.error || 'Failed to load directory', 'error'); return; }

            if (currentPathEl) currentPathEl.textContent = data.current;
            overlay.dataset.currentPath = data.current;

            let html = '';
            // Parent directory row
            if (data.parent !== data.current) {
                html += `<div class="folder-item back-folder-item" data-path="${data.parent}">
                    <div class="folder-icon"><i class="fas fa-level-up-alt"></i></div>
                    <div class="folder-info"><div class="folder-name">..</div></div>
                </div>`;
            }
            if (data.dirs.length === 0) {
                html += '<div style="padding:1rem;text-align:center;color:var(--text-tertiary);">No subdirectories</div>';
            } else {
                data.dirs.forEach(d => {
                    html += `<div class="folder-item" data-path="${d.path}">
                        <div class="folder-icon"><i class="fas fa-folder"></i></div>
                        <div class="folder-info"><div class="folder-name">${d.name}</div></div>
                        <div class="folder-arrow"><i class="fas fa-chevron-right"></i></div>
                    </div>`;
                });
            }
            list.innerHTML = html;
        } catch (err) {
            showNotification('Failed to load directory: ' + err.message, 'error');
        }
    }

    function openDirBrowser(inputEl) {
        const overlay = document.getElementById('dir-browser-overlay');
        if (!overlay) return;
        dirBrowserTargetInput = inputEl;
        const startPath = inputEl ? inputEl.value : '';
        overlay.style.display = 'flex';
        dirBrowserLoad(startPath || '');
    }

    // Open dir browser on Browse button click
    document.addEventListener('click', function(e) {
        if (e.target.closest('#modal-browse-directory-btn')) {
            openDirBrowser(document.getElementById('modal-download-directory'));
            return;
        }
        // Navigate into a subdirectory
        const folderItem = e.target.closest('#dir-browser-list .folder-item');
        if (folderItem) {
            dirBrowserLoad(folderItem.dataset.path);
            return;
        }
        // Select current folder
        if (e.target.closest('#dir-browser-select-btn')) {
            const overlay = document.getElementById('dir-browser-overlay');
            if (dirBrowserTargetInput && overlay) {
                dirBrowserTargetInput.value = overlay.dataset.currentPath || '';
            }
            if (overlay) overlay.style.display = 'none';
            return;
        }
        // Cancel / close
        if (e.target.closest('#dir-browser-cancel-btn') || e.target.closest('#dir-browser-close')) {
            const overlay = document.getElementById('dir-browser-overlay');
            if (overlay) overlay.style.display = 'none';
            return;
        }
        // Click outside the modal container
        const overlay = document.getElementById('dir-browser-overlay');
        if (overlay && e.target === overlay) {
            overlay.style.display = 'none';
        }
    });
})();