using System;
using System.Collections.Generic;
using System.Linq;

namespace LittleLauncher.Models;

/// <summary>A creation template, not a lasting link that can overwrite user customizations.</summary>
/// <param name="Glyph">The Segoe Fluent icon shown beside the name in the Add Launcher menu.</param>
internal sealed record WebLauncherPreset(string Name, string Address, int Width, int Height, string Glyph = WebLauncherPresets.ChatGlyph)
{
    /// <summary>
    /// Creates an independent launcher with roomy dimensions and background
    /// activity. Notification permissions still belong to the browser's normal consent flow.
    /// Existing names are used only to choose a distinguishable name for another instance.
    /// </summary>
    public Launcher Create(IEnumerable<string> existingNames)
    {
        var names = existingNames.ToHashSet(StringComparer.OrdinalIgnoreCase);
        string name = Name;
        for (int suffix = 2; names.Contains(name); suffix++)
        {
            name = $"{Name} ({suffix})";
        }

        var launcher = new Launcher
        {
            Id = Guid.NewGuid().ToString(),
            Name = name,
            Kind = LauncherKinds.Web,
            ShowTitle = true,
            WebSharedProfile = true,
            WebHomeUrl = Address,
            WebFlyoutWidth = Width,
            WebFlyoutHeight = Height,
            WebHiddenPolicy = WebHiddenPolicies.KeepRunning,
        };
        launcher.WebBookmarks.Add(new WebBookmark(Name, Address));
        return launcher;
    }
}

/// <summary>
/// Official web entry points offered by the Add Launcher menu. <c>linux/little_launcher/web_presets.py</c>
/// holds the same list, and a Linux test compares the two.
/// </summary>
internal static class WebLauncherPresets
{
    internal const string ChatGlyph = "\uE8F2";
    private const string MailGlyph = "\uE715";

    public static IReadOnlyList<WebLauncherPreset> All { get; } = Array.AsReadOnly(new[]
    {
        new WebLauncherPreset("WhatsApp", "https://web.whatsapp.com/", 1000, 760),
        new WebLauncherPreset("Google Messages", "https://messages.google.com/web/", 1000, 760),
        new WebLauncherPreset("Messenger", "https://www.messenger.com/", 1000, 760),
        new WebLauncherPreset("Discord", "https://discord.com/app", 1100, 800),
        new WebLauncherPreset("Teams", "https://teams.microsoft.com/", 1200, 800),
        new WebLauncherPreset("Gmail", "https://mail.google.com/mail/", 1200, 800, MailGlyph),
        new WebLauncherPreset("Outlook", "https://outlook.cloud.microsoft/mail/", 1200, 800, MailGlyph),
    });
}
