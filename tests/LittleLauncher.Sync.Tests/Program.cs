using System.Collections.ObjectModel;
using System.Text.Json;
using System.Text.Json.Nodes;
using LittleLauncher;
using LittleLauncher.Classes.Settings;
using LittleLauncher.Models;
using LittleLauncher.Services;

string root = Path.Combine(Path.GetTempPath(), "little-launcher-sync-model-" + Guid.NewGuid());
Directory.CreateDirectory(root);
MainWindow.DirectoryPath = Path.Combine(root, "second");
byte[] png = Convert.FromBase64String("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLttAAAAABJRU5ErkJggg==");
int passed = 0;
void Check(bool value) { if (!value) { throw new Exception("Assertion failed"); } }
async Task Test(string name, Func<Task> body) { await body(); passed++; Console.WriteLine("PASS " + name); }
try
{
    if (args.Length == 3 && args[0] == "--roundtrip")
    {
        using var input = File.OpenRead(args[1]);
        var (models, _, _) = LauncherPayload.Deserialize(input);
        await LauncherPayload.ApplyAsync(models!);
        using var output = LauncherPayload.Serialize(SettingsManager.Current.Launchers);
        File.WriteAllBytes(args[2], output.ToArray());
        Console.WriteLine("Production C# payload round-trip complete");
        return;
    }
    await Test("version 0 settings files load through the store exactly as the old reader read them", () =>
    {
        foreach (var (name, json) in SettingsFixtures.Version0())
        {
            string folder = Path.Combine(root, "settings-" + name);
            Directory.CreateDirectory(folder);
            string path = Path.Combine(folder, "settings.json");
            File.WriteAllText(path, json);

            var result = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations).Load();
            Check(result.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Migrated && result.FileSchemaVersion == 0);
            Check(File.ReadAllText(path + ".v0.bak") == json);
            // Exactly as schema 0 read it, plus the later steps: SFTP servers already set up are
            // listed to be remembered on first contact (schema 2), as the XML import lists them.
            var expected = SettingsFixtures.ReadAsVersion0(json);
            SftpHostKeys.RememberConfiguredServersOnNextConnection(expected);
            Check(SettingsFixtures.Canonical(result.Settings) == SettingsFixtures.Canonical(expected));

            // The upgraded file is the current schema, version first, and loads back unchanged.
            using (var saved = JsonDocument.Parse(File.ReadAllText(path)))
            {
                var first = saved.RootElement.EnumerateObject().First();
                Check(first.Name == "SchemaVersion" && first.Value.GetInt32() == SettingsSchema.Migrations.Count);
                Check(saved.RootElement.TryGetProperty("Startup", out _));
            }

            var again = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations).Load();
            Check(again.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Loaded);
            Check(SettingsFixtures.Canonical(again.Settings) == SettingsFixtures.Canonical(result.Settings));
        }

        return Task.CompletedTask;
    });
    await Test("schema 1 writes defaults, so settings that default on can be turned off", () =>
    {
        string path = Path.Combine(root, "settings-written", "settings.json");
        var store = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations);
        var settings = new LittleLauncher.ViewModels.UserSettings();
        Check(settings.Startup && settings.FlyoutAnimationsEnabled);
        settings.Startup = false;
        settings.FlyoutAnimationsEnabled = false;
        store.Save(settings);

        using (var saved = JsonDocument.Parse(File.ReadAllText(path)))
        {
            Check(!saved.RootElement.GetProperty("Startup").GetBoolean());
            Check(!saved.RootElement.GetProperty("FlyoutAnimationsEnabled").GetBoolean());
            Check(saved.RootElement.GetProperty("AppTheme").GetInt32() == 0);
        }

        var loaded = store.Load();
        Check(loaded.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Loaded);
        Check(!loaded.Settings.Startup && !loaded.Settings.FlyoutAnimationsEnabled);
        return Task.CompletedTask;
    });
    await Test("an unreadable or newer settings file is kept, never silently lost", () =>
    {
        string folder = Path.Combine(root, "settings-damaged");
        Directory.CreateDirectory(folder);
        string path = Path.Combine(folder, "settings.json");
        var store = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations);

        File.WriteAllText(path, "{\"AppTheme\": ");
        var damaged = store.Load();
        Check(damaged.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Unreadable && damaged.NeedsResetNotice);
        Check(File.ReadAllText(path + ".bad") == "{\"AppTheme\": ");
        Check(store.Load().Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Loaded);

        File.WriteAllText(path, "{\"SchemaVersion\": 7, \"AppTheme\": 2, \"FutureSetting\": true}");
        var newer = store.Load();
        Check(newer.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.NewerVersion && newer.Settings.AppTheme == 2);
        Check(File.Exists(path + ".v7.bak") && !newer.NeedsResetNotice);
        return Task.CompletedTask;
    });
    await Test("Reset settings classifies every saved setting once and keeps content", () =>
    {
        var options = WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>.DefaultOptions;
        var current = SettingsFixtures.EverySettingChanged();
        var saved = JsonSerializer.SerializeToNode(current, options)!.AsObject().Select(pair => pair.Key).ToHashSet();
        var kept = SettingsReset.Kept.ToHashSet();
        var reset = SettingsReset.Reset.ToHashSet();

        // Every saved property is in exactly one list, so a new setting cannot be wiped by default.
        Check(kept.Overlaps(reset) == false);
        Check(saved.SetEquals(kept.Union(reset)));

        var defaults = new LittleLauncher.ViewModels.UserSettings();
        var after = JsonSerializer.SerializeToNode(SettingsReset.CarryOver(current, defaults), options)!.AsObject();
        var before = JsonSerializer.SerializeToNode(current, options)!.AsObject();
        var fresh = JsonSerializer.SerializeToNode(defaults, options)!.AsObject();
        foreach (string name in kept)
        {
            Check(JsonNode.DeepEquals(after[name], before[name]));
        }

        foreach (string name in reset)
        {
            Check(JsonNode.DeepEquals(after[name], fresh[name]));
        }

        // The fixture really did change every reset preference, so the comparison above means something.
        Check(reset.All(name => !JsonNode.DeepEquals(before[name], fresh[name])));

        // Named content and setup survive, whatever the lists say, and named preferences reset.
        var carried = SettingsReset.CarryOver(current, new LittleLauncher.ViewModels.UserSettings());
        Check(carried.Launchers.Count == current.Launchers.Count && carried.Launchers[0].Id == current.Launchers[0].Id);
        Check(carried.Launchers[0].Items.Count == current.Launchers[0].Items.Count);
        Check(carried.DisabledLauncherIds.SequenceEqual(current.DisabledLauncherIds));
        Check(carried.SyncProvider == current.SyncProvider && carried.SftpHost == current.SftpHost && carried.WebDavUrl == current.WebDavUrl);
        Check(carried.BrowserExtensions!.Single().Id == "ext" && carried.Startup && carried.LastRunVersion == current.LastRunVersion);
        Check(carried.AppTheme == 0 && carried.LanguageOverride == "" && carried.FlyoutAnimationsEnabled && !carried.DisableWebLauncherShortcuts);
        return Task.CompletedTask;
    });
    await Test("interface language matches Persistent's rules and falls back to English", () =>
    {
        using var _ = new LanguageScope();
        var languages = LittleLauncher.Localization.AppLanguages.Supported;
        string Resolve(params string[] preferences) => languages.Resolve(preferences);
        Check(Resolve("fr-CA") == "fr-CA" && Resolve("fr-BE") == "fr-FR" && Resolve("en-GB") == "en-US");
        Check(Resolve("it-IT", "es-MX") == "es-ES" && Resolve("it-IT") == "en-US");
        Check(Resolve("zh-TW") == "en-US" && Resolve("zh-SG") == "zh-CN" && Resolve("zh-Hant-CN", "ja") == "ja-JP");
        Check(Resolve("ja-JP-u-ca-japanese") == "ja-JP" && Resolve("en-Latn-CA") == "en-CA");

        // A saved choice is normalised; an unknown one means Match device (null).
        Check(languages.NormalizeOverride("ja-jp") == "ja-JP" && languages.NormalizeOverride("it-IT") == null);

        // The embedded catalogs through the kit's lookup: key fallback and single-pass placeholders.
        Check(WinUIAppKit.Localization.UiText.Get("common.ok") == "OK");
        Check(WinUIAppKit.Localization.UiText.Get("no.such.key") == "no.such.key");
        Check(WinUIAppKit.Localization.UiText.Format("system.language.matchDevice", ("language", "{{language}}")) == "Match device ({{language}})");

        // Plurals follow each language's rule: French uses "one" for zero, English does not.
        string english0 = WinUIAppKit.Localization.UiText.Plural("items.dragGroupCount", 0);
        WinUIAppKit.Localization.UiText.UseLanguage("fr-CA");
        string french0 = WinUIAppKit.Localization.UiText.Plural("items.dragGroupCount", 0);
        Check(english0 == WinUIAppKit.Localization.UiText.Catalog("en-US")["items.dragGroupCount.other"].Replace("{{count}}", "0"));
        Check(french0 == WinUIAppKit.Localization.UiText.Catalog("fr-FR")["items.dragGroupCount.one"].Replace("{{count}}", "0"));

        // Every other catalog has exactly the English keys once translations exist.
        var englishCatalog = WinUIAppKit.Localization.UiText.Catalog("en-US");
        foreach (string identity in languages.Identities)
        {
            var translated = WinUIAppKit.Localization.UiText.Catalog(identity);
            Check(translated.Count == englishCatalog.Count && englishCatalog.Keys.All(translated.ContainsKey));
        }
        return Task.CompletedTask;
    });
    await Test("SFTP servers set up before key checking are remembered on first contact, new ones are asked about", () =>
    {
        // A schema 1 file from the release before key checking: the SFTP destination on a custom
        // port, a launcher shared over SFTP (port left out, so 22), and one shared as a file.
        string path = Path.Combine(root, "settings-sftp-upgrade", "settings.json");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path, """
            {"SchemaVersion": 1, "SftpHost": " NAS.Example ", "SftpPort": 2222, "Launchers": [
              {"Id": "shared", "Name": "Shared", "SharedSyncMode": 1, "SharedSftpHost": "share.example"},
              {"Id": "file", "Name": "File", "SharedSyncMode": 0, "SharedSftpHost": "unused.example"}]}
            """);
        var upgraded = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations).Load();
        var settings = upgraded.Settings;
        Check(upgraded.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Migrated);
        Check(settings.SftpRememberOnNextConnection.SequenceEqual(["nas.example:2222", "share.example:22"]));
        Check(settings.SftpKnownHosts.Count == 0);

        // First contact with an existing server: trusted and remembered without a question.
        var key = new SftpHostKey("ssh-ed25519", "SHA256:existingKeyAAAA");
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 2222, key) == SftpHostKeyVerdict.RememberSilently);
        SftpHostKeys.Remember(settings, "nas.example", 2222, key);
        Check(settings.SftpRememberOnNextConnection.SequenceEqual(["share.example:22"]));
        Check(SftpHostKeys.Evaluate(settings, "NAS.example", 2222, key) == SftpHostKeyVerdict.Trusted);

        // The same server on another port, or one added after the update, is new: the user decides.
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, key) == SftpHostKeyVerdict.Unknown);
        var fresh = new LittleLauncher.ViewModels.UserSettings { SftpHost = "new.example" };
        fresh.CompleteInitialization();
        Check(SftpHostKeys.Evaluate(fresh, "new.example", 22, key) == SftpHostKeyVerdict.Unknown);

        // The XML import lists the same servers as the schema step does.
        var legacy = new LittleLauncher.ViewModels.UserSettings { SftpHost = "NAS.Example", SftpPort = 2222 };
        legacy.Launchers.Add(new Launcher { Id = "shared", SharedSyncMode = SharedSyncModes.Sftp, SharedSftpHost = "share.example" });
        legacy.Launchers.Add(new Launcher { Id = "file", SharedSyncMode = SharedSyncModes.File, SharedSftpHost = "unused.example" });
        SftpHostKeys.RememberConfiguredServersOnNextConnection(legacy);
        Check(legacy.SftpRememberOnNextConnection.SequenceEqual(["nas.example:2222", "share.example:22"]));
        return Task.CompletedTask;
    });
    await Test("a matching SFTP key is trusted and a changed one stops sync until accepted on purpose", () =>
    {
        var settings = new LittleLauncher.ViewModels.UserSettings();
        var original = new SftpHostKey("ssh-ed25519", "SHA256:originalKeyAAAA");
        var replaced = new SftpHostKey("ssh-ed25519", "SHA256:replacedKeyBBBB");
        SftpHostKeys.Remember(settings, "nas.example", 22, original);

        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, original) == SftpHostKeyVerdict.Trusted);
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, replaced) == SftpHostKeyVerdict.Changed);
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, replaced with { Algorithm = "rsa-sha2-512" }) == SftpHostKeyVerdict.Changed);
        Check(SftpHostKeys.PreferredAlgorithm(settings, "nas.example", 22) == "ssh-ed25519");

        // One RSA key negotiated as rsa-sha2-256 instead of rsa-sha2-512 is the same key, not a change.
        var rsa = new SftpHostKey("rsa-sha2-512", "SHA256:rsaKeyCCCC");
        SftpHostKeys.Remember(settings, "rsa.example", 22, rsa);
        Check(SftpHostKeys.Evaluate(settings, "rsa.example", 22, rsa with { Algorithm = "rsa-sha2-256" }) == SftpHostKeyVerdict.Trusted);

        // A remembered key wins over the upgrade list, so a changed key is never remembered silently.
        settings.SftpRememberOnNextConnection.Add("nas.example:22");
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, replaced) == SftpHostKeyVerdict.Changed);

        // The refusal the page offers, with plain-language text that differs for a new server.
        var changed = new SftpHostKeyRefusal("nas.example", 22, replaced, original);
        SftpHostKeys.RecordRefusal(changed);
        Check(SftpHostKeys.RefusalFor("NAS.example", 22) == changed && changed.KeyChanged);
        var unknown = new SftpHostKeyRefusal("new.example", 22, replaced, null);
        Check(new SftpHostKeyException(changed).Message == SftpHostKeys.Describe(changed));
        Check(SftpHostKeys.Describe(changed).Contains("nas.example") && SftpHostKeys.Describe(unknown).Contains("new.example"));
        Check(SftpHostKeys.Describe(changed) != SftpHostKeys.Describe(changed with { Remembered = null }));
        Check(!SftpHostKeys.Describe(unknown).StartsWith("syncService."));

        // Accepting the new key on purpose replaces the old one and clears the refusal.
        SftpHostKeys.Remember(settings, "nas.example", 22, replaced);
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, replaced) == SftpHostKeyVerdict.Trusted);
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, original) == SftpHostKeyVerdict.Changed);
        Check(SftpHostKeys.RefusalFor("nas.example", 22) is null && settings.SftpRememberOnNextConnection.Count == 0);
        SftpHostKeys.RecordRefusal(unknown);
        SftpHostKeys.ClearRefusal("new.example", 22);
        Check(SftpHostKeys.RefusalFor("new.example", 22) is null);
        return Task.CompletedTask;
    });
    await Test("a silently remembered SFTP key is checked after a restart, and old files never break settings", () =>
    {
        // An existing setup's first key, remembered and saved, then the app restarts.
        string path = Path.Combine(root, "settings-sftp-restart", "settings.json");
        var store = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations);
        var settings = new LittleLauncher.ViewModels.UserSettings { SftpHost = "nas.example" };
        settings.SftpRememberOnNextConnection.Add("nas.example:22");
        var first = new SftpHostKey("ssh-ed25519", "SHA256:firstContactAAAA");
        Check(SftpHostKeys.Evaluate(settings, "nas.example", 22, first) == SftpHostKeyVerdict.RememberSilently);
        SftpHostKeys.Remember(settings, "nas.example", 22, first);
        store.Save(settings);

        var restarted = store.Load().Settings;
        Check(restarted.SftpRememberOnNextConnection.Count == 0);
        Check(SftpHostKeys.Evaluate(restarted, "nas.example", 22, first) == SftpHostKeyVerdict.Trusted);
        Check(SftpHostKeys.Evaluate(restarted, "nas.example", 22, first with { Fingerprint = "SHA256:otherKeyBBBB" }) == SftpHostKeyVerdict.Changed);

        // The schema step never throws on values the model itself accepts, such as nulls (a throwing
        // step resets settings to defaults), and reads the older shared-launcher form that set SFTP
        // mode from SharedSftpRemotePath.
        string odd = Path.Combine(root, "settings-sftp-odd", "settings.json");
        Directory.CreateDirectory(Path.GetDirectoryName(odd)!);
        File.WriteAllText(odd, """
            {"SchemaVersion": 1, "SftpHost": null, "AppTheme": 2, "Launchers": [
              {"Id": "old", "Name": "Old", "SharedSftpRemotePath": "/srv/share.json", "SharedSftpHost": "legacy.example", "SharedSftpPort": 2200},
              {"Id": "odd", "Name": "Odd", "SharedSyncMode": 1, "SharedSftpHost": null}]}
            """);
        var oddResult = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(odd, SettingsSchema.Migrations).Load();
        Check(oddResult.Outcome == WinUIAppKit.Settings.SettingsLoadOutcome.Migrated && oddResult.Settings.AppTheme == 2);
        Check(oddResult.Settings.SftpRememberOnNextConnection.SequenceEqual(["legacy.example:2200"]));
        return Task.CompletedTask;
    });
    await Test("background sync notifies once per SFTP server and key, never during a user action", async () =>
    {
        var notified = new List<SftpHostKeyRefusal>();
        void Count(SftpHostKeyRefusal refusal) => notified.Add(refusal);
        SftpHostKeys.BackgroundRefusal += Count;
        try
        {
            var settings = new LittleLauncher.ViewModels.UserSettings();
            var first = new SftpHostKeyRefusal("NAS.example", 22, new SftpHostKey("ssh-ed25519", "SHA256:presentedAAAA"), null);

            // Every sync tick refuses again; only the first one notifies, and the notice is kept.
            Check(SftpHostKeys.ReportBackgroundRefusal(settings, first));
            Check(!SftpHostKeys.ReportBackgroundRefusal(settings, first));
            Check(!SftpHostKeys.ReportBackgroundRefusal(settings, first with { Host = "nas.example" }));
            Check(notified.Count == 1 && settings.SftpHostKeyNotices.SequenceEqual(["nas.example:22 SHA256:presentedAAAA"]));

            // After a restart (saved and loaded) it stays quiet for the same key.
            string path = Path.Combine(root, "settings-sftp-notices", "settings.json");
            var store = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations);
            store.Save(settings);
            var restarted = store.Load().Settings;
            Check(!SftpHostKeys.ReportBackgroundRefusal(restarted, first) && notified.Count == 1);

            // A different key, or another server, is news.
            var other = first with { Presented = new SftpHostKey("ssh-ed25519", "SHA256:anotherBBBB") };
            Check(SftpHostKeys.ReportBackgroundRefusal(restarted, other));
            Check(SftpHostKeys.ReportBackgroundRefusal(restarted, first with { Port = 2222 }));
            Check(notified.Count == 3);

            // An action the user started asks instead, even across awaits, and leaves no notice behind.
            var fresh = new LittleLauncher.ViewModels.UserSettings();
            using (SftpHostKeys.UserAction())
            {
                await Task.Yield();
                Check(!SftpHostKeys.ReportBackgroundRefusal(fresh, first));
            }

            Check(fresh.SftpHostKeyNotices.Count == 0 && notified.Count == 3);
            Check(SftpHostKeys.ReportBackgroundRefusal(fresh, first) && notified.Count == 4);

            // Once the user trusts a key for the server, a later refusal for it notifies again.
            SftpHostKeys.Remember(restarted, "nas.example", 22, other.Presented);
            Check(restarted.SftpHostKeyNotices.SequenceEqual(["nas.example:2222 SHA256:presentedAAAA"]));
            var changed = new SftpHostKeyRefusal("nas.example", 22, first.Presented, other.Presented);
            Check(SftpHostKeys.ReportBackgroundRefusal(restarted, changed) && notified.Last() == changed && notified.Count == 5);
        }
        finally
        {
            SftpHostKeys.BackgroundRefusal -= Count;
        }
    });
    await Test("trusted SFTP keys stay in this device's settings and never travel with launchers", () =>
    {
        string path = Path.Combine(root, "settings-known-hosts", "settings.json");
        var store = new WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>(path, SettingsSchema.Migrations);
        var settings = new LittleLauncher.ViewModels.UserSettings();
        settings.Launchers.Add(new Launcher { Id = "shared", Name = "Shared", SharedSyncMode = SharedSyncModes.Sftp, SharedSftpHost = "nas.example" });
        SftpHostKeys.Remember(settings, "nas.example", 22, new SftpHostKey("ssh-ed25519", "SHA256:deviceOnlyKeyAAAA"));
        store.Save(settings);

        var loaded = store.Load().Settings;
        Check(loaded.SftpKnownHosts["nas.example:22"] == new SftpHostKey("ssh-ed25519", "SHA256:deviceOnlyKeyAAAA"));

        using var payload = LauncherPayload.Serialize(loaded.Launchers);
        string synced = System.Text.Encoding.UTF8.GetString(payload.ToArray());
        Check(!synced.Contains("deviceOnlyKey") && !synced.Contains("SftpKnownHosts"));
        return Task.CompletedTask;
    });
    await Test("no sync destination is switched on until one is set up", () =>
    {
        var options = new JsonSerializerOptions { DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault };

        // A fresh install: SyncProvider is SFTP by CLR default, but nothing is configured.
        var fresh = new LittleLauncher.ViewModels.UserSettings();
        fresh.CompleteInitialization();
        Check(fresh.EnabledSyncProviders is { Count: 0 });
        Check(!fresh.IsSyncProviderEnabled(LittleLauncher.Models.SyncProviders.Sftp));

        // A pre-multi-destination file that really used SFTP keeps it.
        var legacy = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>("{\"SftpHost\":\"nas.example\"}", options)!;
        legacy.CompleteInitialization();
        Check(legacy.IsSyncProviderEnabled(LittleLauncher.Models.SyncProviders.Sftp));

        // A legacy folder choice without a folder starts empty; a cloud choice is kept.
        var folder = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>("{\"SyncProvider\":4}", options)!;
        folder.CompleteInitialization();
        Check(folder.EnabledSyncProviders is { Count: 0 });
        var cloud = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>("{\"SyncProvider\":1}", options)!;
        cloud.CompleteInitialization();
        Check(cloud.IsSyncProviderEnabled(LittleLauncher.Models.SyncProviders.OneDrive));

        // A file already migrated by an earlier build with SFTP seeded but no host drops it,
        // keeping any other destination.
        var seeded = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>("{\"EnabledSyncProviders\":[0,2]}", options)!;
        seeded.CompleteInitialization();
        Check(seeded.EnabledSyncProviders!.SequenceEqual([LittleLauncher.Models.SyncProviders.GoogleDrive]));

        // Deliberately everything off stays off and serializes as empty, not absent.
        string saved = JsonSerializer.Serialize(fresh, options);
        Check(JsonDocument.Parse(saved).RootElement.GetProperty("EnabledSyncProviders").GetArrayLength() == 0);
        return Task.CompletedTask;
    });
    await Test("custom image travels with actual envelope and restores at a different local path", async () =>
    {
        string selected = Path.Combine(root, "chosen.png");
        File.WriteAllBytes(selected, png);
        var launcher = new Launcher { Id = "stable", Name = "Mine", TrayIconMode = "Custom", CustomTrayIconPath = selected };
        launcher.Items.Add(new LauncherItem { Path = @"C:\Windows\tool.exe", SupportedOperatingSystems = ["windows"] });
        using var wire = LauncherPayload.Serialize(new ObservableCollection<Launcher> { launcher });
        Check(string.IsNullOrEmpty(launcher.CustomTrayIconData)); // No live model notifications during upload.
        File.Delete(selected);
        var (launchers, _, _) = LauncherPayload.Deserialize(wire);
        Check(launchers![0].CustomTrayIconData.Length > 0);
        await LauncherPayload.ApplyAsync(launchers);
        var received = SettingsManager.Current.Launchers.Single();
        Check(received.CustomTrayIconPath != selected);
        Check(File.ReadAllBytes(received.CustomTrayIconPath).SequenceEqual(png));
        Check(received.Items[0].SupportedOperatingSystems!.SequenceEqual(["windows"]));
        using var back = LauncherPayload.Serialize(SettingsManager.Current.Launchers);
        Check(LauncherPayload.Deserialize(back).Launchers![0].CustomTrayIconData == Convert.ToBase64String(png));
    });
    await Test("a different web-launcher image survives merge and a return upload", async () =>
    {
        var existing = SettingsManager.Current.Launchers.Single();
        string oldPath = existing.CustomTrayIconPath;
        byte[] replacement = Convert.FromBase64String("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYPj/HwADAgH/5ncLrgAAAABJRU5ErkJggg==");
        var downloaded = new Launcher { Id = existing.Id, Kind = LauncherKinds.Web, Name = "Changed", TrayIconMode = "Custom", CustomTrayIconPath = "/foreign/missing.png", CustomTrayIconData = Convert.ToBase64String(replacement) };
        await LauncherPayload.ApplyAsync([downloaded]);
        Check(ReferenceEquals(existing, SettingsManager.Current.Launchers.Single()));
        Check(existing.IsWebLauncher && existing.Name == "Changed" && File.Exists(existing.CustomTrayIconPath));
        Check(existing.CustomTrayIconPath != oldPath);
        Check(File.ReadAllBytes(existing.CustomTrayIconPath).SequenceEqual(replacement));
        Check(existing.CustomTrayIconData == Convert.ToBase64String(replacement));
        using var returned = LauncherPayload.Serialize(SettingsManager.Current.Launchers);
        Check(LauncherPayload.Deserialize(returned).Launchers!.Single().CustomTrayIconData == Convert.ToBase64String(replacement));
    });
    await Test("an older writer with a missing path does not erase the available local custom image", async () =>
    {
        var existing = SettingsManager.Current.Launchers.Single();
        string path = existing.CustomTrayIconPath;
        await LauncherPayload.ApplyAsync([new Launcher { Id = existing.Id, TrayIconMode = "Custom", CustomTrayIconPath = @"Z:\missing.png" }]);
        Check(existing.CustomTrayIconPath == path);
        Check(File.ReadAllBytes(path).SequenceEqual(Convert.FromBase64String(existing.CustomTrayIconData)));
    });
    await Test("malformed portable content fails before the live merge", async () =>
    {
        var existing = SettingsManager.Current.Launchers.Single();
        string name = existing.Name;
        try
        {
            await LauncherPayload.ApplyAsync([new Launcher { Id = existing.Id, Name = "BAD", TrayIconMode = "Custom", CustomTrayIconData = "%%%%" }]);
            throw new Exception("Malformed content was accepted");
        }
        catch (FormatException) { }
        Check(existing.Name == name);
    });
    await Test("a local custom path replacement clears obsolete embedded image data", () =>
    {
        var launcher = new Launcher { CustomTrayIconPath = "old", CustomTrayIconData = Convert.ToBase64String(png) };
        launcher.CustomTrayIconPath = "new";
        Check(launcher.CustomTrayIconData == "");
        return Task.CompletedTask;
    });
    await Test("sessions, pin identity and monitor position never travel on new or existing launchers", async () =>
    {
        var existing = SettingsManager.Current.Launchers.Single();
        existing.WebSessionTabs = ["https://local.example"];
        existing.WebFlyoutPosition = "1,2";
        existing.PinAumid = "local-pin";
        using var wire = LauncherPayload.Serialize(SettingsManager.Current.Launchers);
        var downloaded = LauncherPayload.Deserialize(wire).Launchers!.Single();
        Check(downloaded.WebSessionTabs == null && downloaded.PinAumid == "" && downloaded.WebFlyoutPosition == "");
        downloaded.WebSessionTabs = ["https://foreign.example"];
        downloaded.WebFlyoutPosition = "90,90";
        downloaded.PinAumid = "foreign-pin";
        await LauncherPayload.ApplyAsync([downloaded]);
        Check(existing.WebSessionTabs.Single() == "https://local.example" && existing.PinAumid == "local-pin" && existing.WebFlyoutPosition == "1,2");
        downloaded = new Launcher { Id = "new", WebSessionTabs = ["https://foreign.example"], WebSessionAddress = "foreign.example", PinAumid = "foreign-pin" };
        await LauncherPayload.ApplyAsync([JsonSerializer.Deserialize<Launcher>(JsonSerializer.Serialize(existing))!, downloaded]);
        Check(downloaded.WebSessionTabs == null && downloaded.WebSessionAddress == null && downloaded.PinAumid == "");
    });
    await Test("image content survives arbitrary JSON property order while local path edits invalidate it", () =>
    {
        string json = "{\"CustomTrayIconData\":\"" + Convert.ToBase64String(png) + "\",\"CustomTrayIconPath\":\"foreign.png\",\"TrayIconMode\":\"Custom\"}";
        var model = JsonSerializer.Deserialize<Launcher>(json)!;
        Check(model.CustomTrayIconData == Convert.ToBase64String(png));
        model.CustomTrayIconPath = "locally-chosen.png";
        Check(model.CustomTrayIconData == "");
        return Task.CompletedTask;
    });
    await Test("whole-launcher OS ownership and font preview survive real payload and merge", async () =>
    {
        var legacy = JsonSerializer.Deserialize<Launcher>("{\"Id\":\"legacy\"}")!;
        Check(legacy.Platform == "windows" && legacy.IsSupportedOnThisOperatingSystem);
        var source = new Launcher
        {
            Id = "platform",
            Platform = "linux",
            TrayIconMode = "Glyph:#FF0000:A",
            TrayIconPreviewMode = "Glyph:#FF0000:A",
            TrayIconPreviewData = Convert.ToBase64String(png)
        };
        Check(!source.IsSupportedOnThisOperatingSystem);
        using var stream = LauncherPayload.Serialize(new ObservableCollection<Launcher> { source });
        var (downloaded, _, _) = LauncherPayload.Deserialize(stream);
        Check(downloaded![0].Platform == "linux" && downloaded[0].TrayIconPreviewData == source.TrayIconPreviewData);
        Check(source.TrayIconPreviewData == Convert.ToBase64String(png));
        var web = new Launcher { Kind = LauncherKinds.Web, Platform = "linux" };
        Check(web.IsSupportedOnThisOperatingSystem);
        await LauncherPayload.ApplyAsync(downloaded);
        Check(SettingsManager.Current.Launchers.Single().Platform == "linux");
        var oldPeer = new Launcher { Id = source.Id, Platform = "linux", TrayIconMode = source.TrayIconMode };
        await LauncherPayload.ApplyAsync([oldPeer]);
        Check(SettingsManager.Current.Launchers.Single().TrayIconPreviewData == source.TrayIconPreviewData);
        byte[] oversized = (byte[])png.Clone(); oversized[16] = 0x7f;
        bool rejected = false; try { PortableLauncherIcon.DecodePreview(Convert.ToBase64String(oversized)); } catch (InvalidDataException) { rejected = true; }
        Check(rejected);
    });
    Console.WriteLine($"{passed} production sync/model cases passed");
}
finally { Directory.Delete(root, recursive: true); }

/// <summary>Restores English after a test changes the language.</summary>
sealed class LanguageScope : IDisposable
{
    public void Dispose() => WinUIAppKit.Localization.UiText.UseLanguage(LittleLauncher.Localization.AppLanguages.Supported.Default);
}

/// <summary>
/// Settings files as installed copies wrote them before schema versions (schema 0), and the
/// reader those copies used, so the store's upgrade can be compared against it.
/// </summary>
static class SettingsFixtures
{
    /// <summary>The serializer options of schema 0: defaults omitted.</summary>
    private static readonly JsonSerializerOptions Version0Options = new()
    {
        WriteIndented = true,
        DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault,
    };

    /// <summary>
    /// Real schema 0 shapes: <c>Startup</c> absent (written before it was always written, so off),
    /// <c>Startup</c> on with a few values, and non-default values throughout, written the way
    /// 1.43.0 wrote them (<c>Startup</c> and <c>FlyoutAnimationsEnabled</c> always present).
    /// </summary>
    public static IEnumerable<(string Name, string Json)> Version0()
    {
        yield return ("startup-absent", "{\"LanguageOverride\": \"fr-CA\", \"SftpHost\": \"nas.example\"}");
        yield return ("startup-on", "{\"Startup\": true, \"FlyoutAnimationsEnabled\": false, \"AppTheme\": 2}");

        var full = new LittleLauncher.ViewModels.UserSettings
        {
            AppTheme = 1,
            LanguageOverride = "ja-JP",
            DisableWebLauncherShortcuts = true,
            ShowWebLauncherNotice = true,
            LastRunVersion = "1.43.0",
            SyncProvider = LittleLauncher.Models.SyncProviders.Folder,
            EnabledSyncProviders = [],
            SyncFolderPath = "D:\\Sync",
            SftpHost = "nas.example",
            SftpPort = 2222,
            SftpRemotePath = "",
        };
        full.Launchers.Add(new Launcher { Id = "work", Name = "Work", WebLockSize = true, WebZoomPercent = 125, Platform = "windows" });
        full.Launchers[0].Items.Add(new LauncherItem("Notepad", "notepad.exe", "Notepad24"));
        var node = JsonSerializer.SerializeToNode(full, Version0Options)!.AsObject();
        node["Startup"] = false;
        node["FlyoutAnimationsEnabled"] = false;
        yield return ("non-defaults", node.ToJsonString(Version0Options));
    }

    /// <summary>Settings with every saved value changed from its default, for the reset test.</summary>
    public static LittleLauncher.ViewModels.UserSettings EverySettingChanged()
    {
        var settings = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>(Version0().Last().Json, Version0Options)!;
        settings.Startup = true;
        settings.ProfilesWithoutPasswordManager = ["Shared"];
        settings.PinnedBrowserExtensions = ["ext"];
        settings.BrowserExtensions = [new LittleLauncher.Models.BrowserExtension { Id = "ext", Name = "Extension" }];
        settings.BrowserExtensionFolders = [@"D:\\ext"];
        settings.TaskbarWidgetEnabled = true;
        settings.TaskbarWidgetSelectedMonitor = 2;
        settings.TaskbarWidgetPosition = 1;
        settings.TaskbarWidgetPadding = true;
        settings.TaskbarWidgetManualPadding = 12;
        settings.SettingsWindowX = 10;
        settings.SettingsWindowY = 20;
        settings.SettingsWindowWidth = 900;
        settings.SettingsWindowHeight = 700;
        settings.SettingsWindowMaximized = true;
        settings.NIconHide = true;
        settings.TrayIconMode = 3;
        settings.CustomTrayIconPath = @"C:\\icon.png";
        settings.DisabledLauncherIds = ["work"];
        settings.LaunchersModifiedUtc = new DateTime(2026, 11, 1, 12, 0, 0, DateTimeKind.Utc);
        settings.SftpAutoSync = true;
        settings.SftpAutoSyncInterval = 15;
        settings.SftpUsername = "me";
        settings.SftpPrivateKeyPath = @"C:\\key";
        settings.WebDavUrl = "https://dav.example";
        settings.WebDavUsername = "me";
        settings.LastKnownVersion = "v1.43.0";
        return settings;
    }

    /// <summary>What a schema 0 copy loaded from <paramref name="json"/>: absent Startup meant off.</summary>
    public static LittleLauncher.ViewModels.UserSettings ReadAsVersion0(string json)
    {
        var settings = JsonSerializer.Deserialize<LittleLauncher.ViewModels.UserSettings>(json, Version0Options)!;
        using var saved = JsonDocument.Parse(json);
        if (!saved.RootElement.TryGetProperty("Startup", out _))
        {
            settings.Startup = false;
        }

        return settings;
    }

    /// <summary>Every value of <paramref name="settings"/>, defaults included, for comparison.</summary>
    public static string Canonical(LittleLauncher.ViewModels.UserSettings settings) =>
        JsonSerializer.Serialize(settings, WinUIAppKit.Settings.JsonSettingsStore<LittleLauncher.ViewModels.UserSettings>.DefaultOptions);
}
