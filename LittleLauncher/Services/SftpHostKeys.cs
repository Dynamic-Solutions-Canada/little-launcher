using System.Collections.Concurrent;
using LittleLauncher.ViewModels;
using WinUIAppKit.Localization;

namespace LittleLauncher.Services;

/// <summary>A server's host key as this device remembers it: its type and SHA-256 fingerprint.</summary>
/// <param name="Algorithm">The SSH host key type, such as <c>ssh-ed25519</c>.</param>
/// <param name="Fingerprint">The key's SHA-256 fingerprint in OpenSSH's form, <c>SHA256:...</c>.</param>
public sealed record SftpHostKey(string Algorithm, string Fingerprint);

/// <summary>What to do with the host key a server presented.</summary>
public enum SftpHostKeyVerdict
{
    /// <summary>It is the key this device remembers for the server.</summary>
    Trusted,

    /// <summary>
    /// The first connection to a server that was set up before key checking existed: trust it and
    /// remember it, without asking, so updating the app never interrupts a working setup.
    /// </summary>
    RememberSilently,

    /// <summary>A server this device has never connected to: the user must confirm the key first.</summary>
    Unknown,

    /// <summary>The server presented a different key than the one remembered: sync with it stops.</summary>
    Changed,
}

/// <summary>A connection that stopped because its host key was not trusted, kept for the page to offer.</summary>
/// <param name="Host">The server name as the user typed it, for messages.</param>
/// <param name="Port">The SSH port.</param>
/// <param name="Presented">The key the server presented.</param>
/// <param name="Remembered">The key remembered before, when the key changed; null for an unknown server.</param>
public sealed record SftpHostKeyRefusal(string Host, int Port, SftpHostKey Presented, SftpHostKey? Remembered)
{
    /// <summary>True when the server presented a different key than the remembered one.</summary>
    public bool KeyChanged => Remembered is not null;
}

/// <summary>
/// Thrown when an SFTP connection stops because the server's key is not trusted. Its message is
/// the plain-language explanation shown to the user, so callers that report <c>ex.Message</c>
/// show it unchanged.
/// </summary>
public sealed class SftpHostKeyException(SftpHostKeyRefusal refusal) : Exception(SftpHostKeys.Describe(refusal))
{
    /// <summary>The refused key, for the page that offers to trust it.</summary>
    public SftpHostKeyRefusal Refusal { get; } = refusal;
}

/// <summary>
/// Host key checking for SFTP sync: which server keys this device trusts, and the decision for a
/// key a server presents. Without it, any machine that can answer for the server's address would
/// receive the sync password or SSH key login and the launchers.
/// </summary>
/// <remarks>
/// <para>Trusted keys are kept per device in <see cref="UserSettings.SftpKnownHosts"/>, beside the
/// other SFTP settings, keyed by server and port, so one entry serves both the global SFTP
/// destination and shared launchers on the same server. They are never put on a
/// <c>Launcher</c>: launchers travel through sync and shared files, and a key supplied by whoever
/// controls those copies would defeat the check. Fingerprints are public, so they are not
/// credentials (SEC-1) and may appear in logs; nothing here touches a password or key file.</para>
/// <para>Servers configured before this check existed are listed in
/// <see cref="UserSettings.SftpRememberOnNextConnection"/> by the settings schema step that
/// introduced it; their first key is remembered silently. Any other server's first key must be
/// confirmed by the user, and a changed key stops sync until the user accepts it on purpose.</para>
/// <para>Dependency-free apart from the settings model and the kit's text, so the Sync harness can
/// compile it in. Callers save the settings after a change.</para>
/// </remarks>
public static class SftpHostKeys
{
    /// <summary>
    /// The last refused key for each server, so a page can offer to trust it after a failed
    /// action. In memory only: a refusal is re-detected on the next connection anyway.
    /// </summary>
    private static readonly ConcurrentDictionary<string, SftpHostKeyRefusal> Refusals = new();

    /// <summary>
    /// Guards the two settings lists: keys are checked on SSH.NET's threads while another
    /// connection may be remembering one.
    /// </summary>
    private static readonly object Gate = new();

    /// <summary>
    /// The key used for a server in the settings and the refusal list: host in lower case, then
    /// the port, so <c>NAS.example</c> and <c>nas.example</c> on port 22 are the same server.
    /// </summary>
    public static string Endpoint(string host, int port) =>
        $"{host.Trim().ToLowerInvariant()}:{(port > 0 ? port : 22)}";

    /// <summary>
    /// Decides whether to trust the key a server presented. Reads <paramref name="settings"/> and
    /// never changes it.
    /// </summary>
    /// <param name="settings">This device's settings, with the remembered keys.</param>
    /// <param name="host">The server name.</param>
    /// <param name="port">The SSH port.</param>
    /// <param name="presented">The key the server presented.</param>
    public static SftpHostKeyVerdict Evaluate(UserSettings settings, string host, int port, SftpHostKey presented)
    {
        string endpoint = Endpoint(host, port);

        lock (Gate)
        {
            return EvaluateLocked(settings, endpoint, presented);
        }
    }

    /// <summary><see cref="Evaluate"/> for a normalized endpoint, with <see cref="Gate"/> held.</summary>
    private static SftpHostKeyVerdict EvaluateLocked(UserSettings settings, string endpoint, SftpHostKey presented)
    {
        if (settings.SftpKnownHosts.TryGetValue(endpoint, out var known))
        {
            // The fingerprint identifies the key, its type included. The algorithm is not compared:
            // one RSA key is presented as rsa-sha2-256 or rsa-sha2-512 depending on negotiation, and
            // that must not look like a changed key. It only steers the negotiation (PreferredAlgorithm).
            bool same = string.Equals(known.Fingerprint, presented.Fingerprint, StringComparison.Ordinal);
            return same ? SftpHostKeyVerdict.Trusted : SftpHostKeyVerdict.Changed;
        }

        bool existingSetup = settings.SftpRememberOnNextConnection.Contains(endpoint, StringComparer.Ordinal);
        return existingSetup ? SftpHostKeyVerdict.RememberSilently : SftpHostKeyVerdict.Unknown;
    }

    /// <summary>
    /// The key type to ask the server for first, so a server offering several keys keeps
    /// presenting the remembered one; null when nothing is remembered.
    /// </summary>
    public static string? PreferredAlgorithm(UserSettings settings, string host, int port) =>
        Remembered(settings, host, port)?.Algorithm;

    /// <summary>The key this device trusts for the server, or null when none is remembered.</summary>
    public static SftpHostKey? Remembered(UserSettings settings, string host, int port)
    {
        lock (Gate)
        {
            return settings.SftpKnownHosts.TryGetValue(Endpoint(host, port), out var known) ? known : null;
        }
    }

    /// <summary>
    /// Trusts <paramref name="key"/> for the server from now on, replacing any earlier key, and
    /// clears the server's pending refusal and upgrade entry. The caller saves the settings.
    /// </summary>
    public static void Remember(UserSettings settings, string host, int port, SftpHostKey key)
    {
        string endpoint = Endpoint(host, port);
        lock (Gate)
        {
            settings.SftpKnownHosts[endpoint] = key;
            settings.SftpRememberOnNextConnection.RemoveAll(entry => entry == endpoint);

            // The user has acted on this server, so a later refusal for it notifies again.
            settings.SftpHostKeyNotices.RemoveAll(notice => notice.StartsWith(endpoint + " ", StringComparison.Ordinal));
        }

        Refusals.TryRemove(endpoint, out _);
    }

    /// <summary>
    /// Lists every SFTP server <paramref name="settings"/> already uses (the SFTP destination and
    /// launchers shared over SFTP) to be remembered on its next connection. For settings carried
    /// over from before key checking by a path the schema steps do not run, the legacy XML import.
    /// </summary>
    public static void RememberConfiguredServersOnNextConnection(UserSettings settings)
    {
        var servers = new List<(string Host, int Port)> { (settings.SftpHost, settings.SftpPort) };
        servers.AddRange(settings.Launchers
            .Where(launcher => launcher.IsSftpSync)
            .Select(launcher => (launcher.SharedSftpHost, launcher.SharedSftpPort)));

        lock (Gate)
        {
            foreach (var (host, port) in servers.Where(server => !string.IsNullOrWhiteSpace(server.Host)))
            {
                string endpoint = Endpoint(host, port);
                if (!settings.SftpKnownHosts.ContainsKey(endpoint) && !settings.SftpRememberOnNextConnection.Contains(endpoint))
                {
                    settings.SftpRememberOnNextConnection.Add(endpoint);
                }
            }
        }
    }

    /// <summary>Records a refused key so the page can offer to trust it.</summary>
    public static void RecordRefusal(SftpHostKeyRefusal refusal) =>
        Refusals[Endpoint(refusal.Host, refusal.Port)] = refusal;

    /// <summary>True while code runs inside <see cref="UserAction"/>; flows through awaits.</summary>
    private static readonly AsyncLocal<bool> InUserAction = new();

    /// <summary>
    /// Raised once per server and key when sync the user did not start stops on that key, so the
    /// app can show a notification. May be raised on a background thread.
    /// </summary>
    public static event Action<SftpHostKeyRefusal>? BackgroundRefusal;

    /// <summary>
    /// Marks the code in the returned scope as an action the user started, which asks about the
    /// key itself; refusals inside it never raise <see cref="BackgroundRefusal"/>.
    /// </summary>
    /// <returns>Dispose to end the scope.</returns>
    public static IDisposable UserAction()
    {
        bool outer = InUserAction.Value;
        InUserAction.Value = true;
        return new Scope(() => InUserAction.Value = outer);
    }

    /// <summary>
    /// Raises <see cref="BackgroundRefusal"/> for a refusal outside a user action, the first time
    /// this server presents this key. The notice is remembered in <paramref name="settings"/>
    /// (<see cref="UserSettings.SftpHostKeyNotices"/>) so it is not repeated on every sync tick or
    /// launch, until the user trusts a key for the server. The caller saves the settings.
    /// </summary>
    /// <returns>True when the event was raised and the settings changed.</returns>
    public static bool ReportBackgroundRefusal(UserSettings settings, SftpHostKeyRefusal refusal)
    {
        if (InUserAction.Value)
        {
            return false;
        }

        string notice = NoticeId(refusal);
        lock (Gate)
        {
            if (settings.SftpHostKeyNotices.Contains(notice, StringComparer.Ordinal))
            {
                return false;
            }

            settings.SftpHostKeyNotices.Add(notice);
        }

        BackgroundRefusal?.Invoke(refusal);
        return true;
    }

    /// <summary>One notice per server and presented key: <c>host:port fingerprint</c>.</summary>
    private static string NoticeId(SftpHostKeyRefusal refusal) =>
        $"{Endpoint(refusal.Host, refusal.Port)} {refusal.Presented.Fingerprint}";

    /// <summary>Runs an action when disposed, for <see cref="UserAction"/>.</summary>
    private sealed class Scope(Action end) : IDisposable
    {
        public void Dispose() => end();
    }

    /// <summary>Forgets the server's last refusal, before a new attempt that will report its own.</summary>
    public static void ClearRefusal(string host, int port) => Refusals.TryRemove(Endpoint(host, port), out _);

    /// <summary>The key last refused for the server, if any.</summary>
    public static SftpHostKeyRefusal? RefusalFor(string host, int port) =>
        Refusals.TryGetValue(Endpoint(host, port), out var refusal) ? refusal : null;

    /// <summary>
    /// The plain-language explanation of a refusal, for the error the user sees. A changed key
    /// says what it can mean without alarming wording; an unknown server says what to do.
    /// </summary>
    public static string Describe(SftpHostKeyRefusal refusal) =>
        refusal.KeyChanged
            ? UiText.Format("syncService.sftp.hostKey.changed", ("host", refusal.Host))
            : UiText.Format("syncService.sftp.hostKey.unknown", ("host", refusal.Host));
}
