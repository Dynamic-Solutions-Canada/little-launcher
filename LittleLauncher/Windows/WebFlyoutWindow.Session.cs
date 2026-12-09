using LittleLauncher.Classes.Settings;
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;

namespace LittleLauncher.Windows;

/// <summary>
/// Continue where you left off: the pages a launcher had open, across a restart.
/// </summary>
/// <remarks>
/// <para><c>_rememberedUrl</c> already carries the launcher's own tab through an idle unload, but
/// only in memory — quitting Little Launcher forgot it, and forgot every other tab outright. A
/// launcher used as a small browser therefore came back at its address with the rest gone.</para>
/// <para><b>Written as it changes, restored whenever its browsers have been unloaded.</b> Restoring happens when the
/// launcher is <em>opened</em>, never at startup, which is what keeps the resource contract: a
/// launcher nobody opens still builds nothing, and one that is opened pays exactly what its tabs
/// cost — which is what they were already costing before the restart. All but the active tab are
/// built in the background, so only the page being looked at renders.</para>
/// <para>The addresses are the whole session. Scroll position, form state and history are not
/// carried: they live in the browser that was torn down, and promising them would mean keeping it.
/// This is the same bargain <c>Ctrl+Shift+T</c> makes.</para>
/// </remarks>
public sealed partial class WebFlyoutWindow
{
    /// <summary>Guards the save while a restore is mid-flight.</summary>
    /// <remarks>
    /// Restoring creates tabs, and creating a tab saves the session. Without this the half-built
    /// list would be written over the stored one, and a crash mid-restore would leave the launcher
    /// with whichever tabs happened to exist at that moment.
    /// </remarks>
    private bool _restoringSession;

    /// <summary>How long in-page address changes settle before the session is written.</summary>
    private static readonly TimeSpan SessionSaveDelay = TimeSpan.FromSeconds(2);

    /// <summary>Coalesces the saves <see cref="QueueSessionSave"/> asks for; created on first use.</summary>
    private Microsoft.UI.Dispatching.DispatcherQueueTimer? _sessionSaveTimer;

    /// <summary>Saves the session shortly, coalescing repeat requests into one write.</summary>
    /// <remarks>
    /// For in-page address changes, which some sites make constantly: a map rewriting its URL on
    /// every pan, or a page tracking the section scrolled to. Each save writes the whole settings
    /// file on the UI thread, so these wait for the address to settle. <see cref="UnloadWebView"/>
    /// cancels a pending one and saves directly, so a teardown never loses the last change.
    /// </remarks>
    private void QueueSessionSave()
    {
        if (_sessionSaveTimer == null)
        {
            _sessionSaveTimer = DispatcherQueue.CreateTimer();
            _sessionSaveTimer.Interval = SessionSaveDelay;
            _sessionSaveTimer.IsRepeating = false;
            _sessionSaveTimer.Tick += (_, _) => SaveSession();
        }

        // Restarting is what makes it a debounce: the write happens once the changes stop.
        _sessionSaveTimer.Stop();
        _sessionSaveTimer.Start();
    }

    /// <summary>Drops a save <see cref="QueueSessionSave"/> has not run yet.</summary>
    private void CancelQueuedSessionSave() => _sessionSaveTimer?.Stop();

    /// <summary>Records the open tabs, so the next run can put them back.</summary>
    /// <remarks>
    /// <b>No tabs is never a session.</b> A launcher reaches zero tabs two ways, and only one of
    /// them is the user saying so: closing the last tab, which calls <see cref="ClearSession"/>
    /// itself. The other is teardown, and the default hidden policy performs one on a timer:
    /// <c>UnloadWebView</c> closes every browser and then refreshes the strip, which lands here
    /// with an empty list and wrote the session away. So a launcher left alone for
    /// <c>WebIdleUnloadMinutes</c> silently forgot every tab it had, which is exactly what the
    /// feature exists to prevent, and what "I lost all my tabs again" was.
    /// </remarks>
    internal void SaveSession()
    {
        if (_restoringSession)
        {
            return;
        }

        if (_tabs.Count == 0)
        {
            return;
        }

        var urls = new List<string>();
        foreach (var tab in _tabs)
        {
            string url = "";
            try { url = tab.View.CoreWebView2?.Source ?? ""; }
            catch (Exception ex) { Logger.Debug(ex, "Reading a tab's address failed for launcher {Name}", _launcher.Name); }

            // A browser that has been created but has not navigated yet reports Source as the
            // *empty string*, not null — so `?? NavigatedUrl` never fired and this whole save ran
            // during tab creation, found nothing, and wrote nothing. A launcher whose single tab
            // then never changed had no session recorded at all, which is exactly what "my tabs
            // are not coming back" looked like.
            // The initial document can also be about:blank while the requested page is pending.
            // Keep that destination until the browser has committed a real address.
            if (IsBlankAddress(url))
            {
                url = tab.NavigatedUrl;
            }

            url = NormalizeUrl(url);
            if (string.IsNullOrEmpty(url) || url.Equals("about:blank", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            urls.Add(url);
        }

        int active = _activeTab == null ? 0 : Math.Max(0, _tabs.IndexOf(_activeTab));

        // Nothing to say is said as nothing: no addresses is stored as null, which is never
        // written, so a launcher that has never been opened carries no session at all. Only
        // reachable now for tabs that exist but have no address yet, never for a teardown.
        var stored = urls.Count == 0 ? null : urls;

        string? address = SessionAddress();

        if (SameAsStored(stored, active)
            && string.Equals(_launcher.WebSessionAddress, address, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        _launcher.WebSessionTabs = stored;
        _launcher.WebSessionActiveTab = active;
        _launcher.WebSessionAddress = address;
        SettingsManager.SaveSettings();
    }

    /// <summary>The address to record with the session.</summary>
    /// <remarks>
    /// The address can change while a link tab is in front, which leaves the home tab on the old page
    /// until it is next shown. The old address is kept until then, so a restart still moves it.
    /// </remarks>
    private string? SessionAddress() =>
        FindHomeTab(PrimaryTabKey) is { } home && !home.StandsFor(NormalizeUrl(CurrentTargetUrl()))
            ? _launcher.WebSessionAddress
            : _launcher.WebAddress;

    /// <summary>Whether the launcher still opens where it did when the session was saved.</summary>
    /// <remarks>An address the user steered to this run outranks the configured one either way.</remarks>
    private bool SessionMatchesAddress() =>
        !string.IsNullOrEmpty(_rememberedUrl)
        || _launcher.WebSessionAddress == null
        || string.Equals(_launcher.WebSessionAddress, _launcher.WebAddress, StringComparison.OrdinalIgnoreCase);

    /// <summary>True when the launcher already holds this exact session, so nothing need be written.</summary>
    /// <remarks>
    /// This runs on every tab change and every navigation of a launcher's own tab, which for a chat
    /// app is often — and each save writes the whole settings file. Comparing first turns the common
    /// case, where nothing actually moved, into no write at all.
    /// </remarks>
    private bool SameAsStored(List<string>? urls, int active)
    {
        if (_launcher.WebSessionActiveTab != active)
        {
            return false;
        }

        var stored = _launcher.WebSessionTabs;
        if (stored == null || urls == null)
        {
            return stored == null && urls == null;
        }

        return stored.SequenceEqual(urls, StringComparer.OrdinalIgnoreCase);
    }

    /// <summary>Forgets the session — the launcher was closed down to nothing.</summary>
    internal void ClearSession()
    {
        if (_launcher.WebSessionTabs == null && _launcher.WebSessionActiveTab == 0)
        {
            return;
        }

        _launcher.WebSessionTabs = null;
        _launcher.WebSessionActiveTab = 0;
        _launcher.WebSessionAddress = null;
        SettingsManager.SaveSettings();
    }

    /// <summary>True when stored pages have no live browsers and are not already being restored.</summary>
    private bool HasSessionToRestore =>
        !_restoringSession && _tabs.Count == 0 && _launcher.WebSessionTabs is { Count: > 0 };

    /// <summary>
    /// Rebuilds the tabs this launcher had open.
    /// </summary>
    /// <remarks>
    /// The active tab is created first and in the foreground, so the page the user was last looking
    /// at is the one that appears and starts loading; the rest follow behind it. Doing it the other
    /// way round would show whichever tab happened to be first and then swap under them.
    /// </remarks>
    private async Task RestoreSessionAsync()
    {
        var urls = _launcher.WebSessionTabs?.ToList() ?? [];

        if (urls.Count == 0)
        {
            return;
        }

        int active = urls.Count == 0 ? 0 : Math.Clamp(_launcher.WebSessionActiveTab, 0, urls.Count - 1);

        // Set before the first await: a second show must not start another restore. Once the
        // browsers are unloaded, an empty live list allows the next open to restore them again.
        _restoringSession = true;
        try
        {
            // The launcher's own tab is a role, not an address, and exactly one of the restored
            // tabs has to hold it: everything that asks "is this the launcher's page?" - adopting
            // its icon, letting a settings change re-navigate it - goes unanswered otherwise, and
            // silently, since a launcher with no home tab simply never qualifies for any of it.
            //
            // Matching on the address alone was too strict to hold it. An app that redirects on
            // sign-in never comes back on the URL it was configured with: Discord is set to
            // discord.com/app and is at /channels/{whatever you read last} within a second, so the
            // saved session never matched, no tab took the role, and the launcher's icon was stuck
            // on the 16px favicon for the life of the install. Falling back to the same host is
            // what "the launcher's own page" actually means - a link tab, the thing the role exists
            // to exclude, is by definition somewhere a page sent the user, which is elsewhere.
            int home = IndexOfHomeTab(urls);
            string? homeUrl = SessionMatchesAddress() ? NormalizeUrl(CurrentTargetUrl()) : null;

            for (int i = 0; i < urls.Count; i++)
            {
                string url = urls[i];
                bool isHome = i == home;

                await CreateTabAsync(
                    homeKey: isHome ? PrimaryTabKey : null,
                    navigateTo: url,
                    background: i != active,
                    restoredForUrl: isHome ? homeUrl : null);
            }
        }
        catch (Exception ex)
        {
            Logger.Warn(ex, "Restoring the session failed for launcher {Name}", _launcher.Name);
        }
        finally
        {
            _restoringSession = false;
        }

        // Written once at the end, so the stored list reflects what actually came back rather than
        // each step of it.
        SaveSession();
    }

    /// <summary>
    /// Which restored tab should come back as the launcher's own, or -1 when none of them should.
    /// </summary>
    /// <remarks>
    /// The configured address first, since a launcher still sitting on it is the unambiguous case.
    /// Otherwise the first tab on the same host, which is the launcher's page after it has
    /// redirected, signed in, or simply been navigated within the app. If nothing shares the host
    /// then the launcher's own page is genuinely not open and no tab takes the role - handing it to
    /// an unrelated site would be worse than leaving it vacant.
    /// </remarks>
    private int IndexOfHomeTab(List<string> urls)
    {
        string home = NormalizeUrl(CurrentTargetUrl());
        if (string.IsNullOrEmpty(home))
        {
            return -1;
        }

        int exact = urls.FindIndex(u => string.Equals(u, home, StringComparison.OrdinalIgnoreCase));
        if (exact >= 0)
        {
            return exact;
        }

        string host = HostOf(home);
        if (string.IsNullOrEmpty(host))
        {
            return -1;
        }

        return urls.FindIndex(u => string.Equals(HostOf(u), host, StringComparison.OrdinalIgnoreCase));
    }
}
