using System.Text.Json.Nodes;

namespace LittleLauncher.Classes.Settings;

/// <summary>
/// The settings file's schema steps (CONF-3), for winui-app-kit's <c>JsonSettingsStore</c>. The step
/// at index <c>n</c> upgrades a file from schema version <c>n</c> to <c>n + 1</c>; a file with no
/// <c>SchemaVersion</c> is version 0, so the current version is the number of steps.
/// </summary>
/// <remarks>
/// <para>Steps are never removed, reordered or edited once shipped: an installed copy may be any
/// number of versions behind. Each step works on the JSON as it was written then, so it names
/// properties by their stored spelling, not with <c>nameof</c>, which would follow a later rename.</para>
/// <para>Dependency-free (no WinUI, no app services) so the settings harness under <c>tests/</c>
/// can compile it in and run every step against real version 0 files.</para>
/// </remarks>
internal static class SettingsSchema
{
    /// <summary>Every step, in order. The current schema version is <c>Migrations.Count</c>.</summary>
    public static IReadOnlyList<Action<JsonObject>> Migrations { get; } =
    [
        WrittenDefaults,
        RememberExistingSftpServers,
    ];

    /// <summary>
    /// Version 0 to 1: the switch from omitted defaults to written defaults.
    /// </summary>
    /// <remarks>
    /// <para>Version 0 files were written with <c>WhenWritingDefault</c>, which left out every
    /// property holding its CLR default (<c>false</c>, <c>0</c>, null). Read back, a missing key
    /// takes the constructor's value, and the model was arranged so that matched what had been
    /// meant, with one exception handled here.</para>
    /// <para><c>Startup</c> defaults to <c>true</c>, but files written before it was always
    /// written stored "off" by leaving it out. A missing <c>Startup</c> therefore means off, the
    /// rule the old loader applied on every read. Every other missing key already loads as it
    /// always has, so nothing else changes.</para>
    /// </remarks>
    private static void WrittenDefaults(JsonObject root)
    {
        if (!root.ContainsKey("Startup"))
        {
            root["Startup"] = false;
        }
    }

    /// <summary>
    /// Version 1 to 2: SFTP host key checking. Lists every SFTP server already set up, so the first
    /// key each presents is remembered without asking; a server added later must be confirmed.
    /// </summary>
    /// <remarks>
    /// <para>Covers the SFTP destination (<c>SftpHost</c>, <c>SftpPort</c>) and every launcher shared
    /// over SFTP: <c>SharedSyncMode</c> 1, or the older <c>SharedSftpRemotePath</c> form, which set
    /// that mode when loaded with no <c>SharedPath</c>. A missing port is 22 and a missing mode is 0
    /// (file), as schema 0 files left defaults out. Entries use the same <c>host:port</c> form as
    /// <c>SftpHostKeys.Endpoint</c>, which this step must not call: a shipped step never changes with
    /// later code.</para>
    /// <para>Never throws: the store treats a failing step as an unreadable file and starts from
    /// defaults, so a value of an unexpected type is skipped instead.</para>
    /// </remarks>
    private static void RememberExistingSftpServers(JsonObject root)
    {
        var servers = new List<string>();

        void Add(JsonNode? host, JsonNode? port)
        {
            string name = Text(host)?.Trim().ToLowerInvariant() ?? "";
            if (name.Length == 0)
            {
                return;
            }

            int number = Number(port) ?? 22;
            string server = $"{name}:{(number > 0 ? number : 22)}";
            if (!servers.Contains(server))
            {
                servers.Add(server);
            }
        }

        Add(root["SftpHost"], root["SftpPort"]);

        if (root["Launchers"] is JsonArray launchers)
        {
            foreach (var launcher in launchers.OfType<JsonObject>())
            {
                // SharedSyncModes.Sftp, by value: the mode numbers are stored and never change.
                bool sftpMode = Number(launcher["SharedSyncMode"]) == 1;
                bool legacySftp = !string.IsNullOrEmpty(Text(launcher["SharedSftpRemotePath"]))
                    && string.IsNullOrEmpty(Text(launcher["SharedPath"]));
                if (sftpMode || legacySftp)
                {
                    Add(launcher["SharedSftpHost"], launcher["SharedSftpPort"]);
                }
            }
        }

        root["SftpRememberOnNextConnection"] = new JsonArray(servers.Select(server => (JsonNode?)server).ToArray());
    }

    /// <summary>The node's text, or null when it is missing or not a string.</summary>
    private static string? Text(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<string>(out var text) ? text : null;

    /// <summary>The node's whole number, or null when it is missing or not one.</summary>
    private static int? Number(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<int>(out int number) ? number : null;
}
