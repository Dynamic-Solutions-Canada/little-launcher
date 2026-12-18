using LittleLauncher.Classes.Settings;
using LittleLauncher.Services;
using WinUIAppKit.Localization;
using WinUIAppKit.Windowing;

namespace LittleLauncher.Pages;

/// <summary>
/// Asks the user whether to trust an SFTP server's key after a sync action stopped on it
/// (<see cref="SftpHostKeys"/>). Used by the Sync page and shared launchers, only for actions the
/// user started: background sync never asks, it just waits until the key is confirmed here.
/// </summary>
/// <remarks>
/// Questions go through winui-app-kit's <c>ConfirmDialog</c> (UI-6), whose default is Cancel, so
/// pressing Enter never trusts a key by accident.
/// </remarks>
internal static class SftpHostKeyPrompt
{
    private static readonly NLog.Logger Logger = NLog.LogManager.GetCurrentClassLogger();

    /// <summary>
    /// Runs a sync action against an SFTP server. When it stops because the server's key is not
    /// trusted yet, or changed, asks the user, and runs it once more if they trust the key.
    /// </summary>
    /// <param name="host">The SFTP server the action connects to; empty when it uses none.</param>
    /// <param name="port">Its SSH port.</param>
    /// <param name="action">The action, which reports success and the message to show.</param>
    /// <returns>The last run's result.</returns>
    public static async Task<(bool Success, string Message)> RunAsync(
        string host, int port, Func<Task<(bool Success, string Message)>> action)
    {
        // Only a refusal from this run counts: an older one could be about a different failure.
        SftpHostKeys.ClearRefusal(host, port);

        // The user started this, so a refusal is asked about here, not notified.
        using var userAction = SftpHostKeys.UserAction();

        // Asked whenever this run recorded a refusal, success or not: with several destinations an
        // upload can succeed elsewhere, and a download can come from another destination.
        var result = await action();
        if (await OfferTrustAsync(host, port))
        {
            result = await action();
        }

        return result;
    }

    /// <summary>
    /// When the server's key was just refused, shows the key and asks whether to trust it. A
    /// changed key shows the old and new fingerprints and asks to accept the new one on purpose.
    /// </summary>
    /// <returns>True when the user trusted the key, which is then remembered and saved.</returns>
    public static async Task<bool> OfferTrustAsync(string host, int port)
    {
        if (string.IsNullOrWhiteSpace(host)
            || SftpHostKeys.RefusalFor(host, port) is not { } refusal
            || SettingsWindow.GetCurrent() is not { } window)
        {
            return false;
        }

        string presented = Describe(refusal.Presented);
        bool trusted = refusal.Remembered is { } previous
            ? await ConfirmDialog.ConfirmAsync(
                window,
                UiText.Get("syncService.sftp.hostKey.changedTitle"),
                UiText.Format("syncService.sftp.hostKey.changedBody",
                    ("host", refusal.Host), ("previous", Describe(previous)), ("fingerprint", presented)),
                UiText.Get("syncService.sftp.hostKey.changedButton"))
            : await ConfirmDialog.ConfirmAsync(
                window,
                UiText.Get("syncService.sftp.hostKey.trustTitle"),
                UiText.Format("syncService.sftp.hostKey.trustBody", ("host", refusal.Host), ("fingerprint", presented)),
                UiText.Get("syncService.sftp.hostKey.trustButton"));

        if (!trusted)
        {
            return false;
        }

        SftpHostKeys.Remember(SettingsManager.Current, refusal.Host, refusal.Port, refusal.Presented);
        SettingsManager.SaveSettings();
        Logger.Info($"User trusted the SFTP host key for {refusal.Host}:{refusal.Port} ({refusal.Presented.Algorithm} {refusal.Presented.Fingerprint})");
        return true;
    }

    /// <summary>
    /// A key as people compare it with <c>ssh-keygen -l</c>: its type, then its fingerprint. The
    /// fingerprint has its own line, because sharing one made the dialog wrap in the middle of it
    /// (at a <c>+</c> or <c>/</c>), which makes two keys hard to compare.
    /// </summary>
    private static string Describe(SftpHostKey key) => $"{key.Algorithm}\n{key.Fingerprint}";
}
