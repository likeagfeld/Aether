// Aether Card Manager, GPL-3.0-or-later.
// The installers' --dry-run output in plain words: online/dreampi/install.sh's (and online/service's) "would ..." lines,
// each turned into one sentence the setup's Preview step shows. A line it does not know is shown as it is (cleaned of
// its prefix), never dropped, so a change to the scripts can not hide a step from the user.
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online.Setup;

public sealed class SetupPlan
{
    /// <summary>What will be done, in order, one sentence each.</summary>
    public List<string> Steps { get; } = [];
    /// <summary>Lines the explainer did not know, shown as they are (tests keep this empty for the scripts' output).</summary>
    public List<string> Unknown { get; } = [];
    /// <summary>The installer refuses: 7926 goes to another host (why, in plain words). Nothing is installed.</summary>
    public string? Refused { get; set; }
    /// <summary>R11's switchboard helper answers 7926 here already: it is reused, ours is not run.</summary>
    public bool Shared { get; set; }
    /// <summary>The companion page's address as the installer printed it (its port is the helper's, never assumed).</summary>
    public string? PageUrl { get; set; }
    /// <summary>The routes are in place already.</summary>
    public bool RoutesInPlace { get; set; }
    public string Raw { get; set; } = "";

    static readonly Regex Prefix = new(@"^aether-(?:un)?install: ", RegexOptions.Compiled);
    static readonly Regex Page = new(@"^companion page: (https?://\S+?)/?(?: |$)", RegexOptions.Compiled);
    static readonly Regex Add = new(@"^routes: would: add \[server:(\d+)\] -> ([\w.:-]+)$", RegexOptions.Compiled);
    static readonly Regex Repoint = new(@"^routes: would: repoint \[server:(\d+)\] from port (\S+) to (\d+)$", RegexOptions.Compiled);
    static readonly Regex Elsewhere = new(@"^routes: note: \[server:7926\] goes to (\S+) \(([^)]*)\)", RegexOptions.Compiled);
    static readonly Regex NotOurs = new(@"^routes: note: \[([^\]]+)\] \(([^)]*)\) is not ours", RegexOptions.Compiled);

    static readonly (Regex Line, string? Say)[] Known =
    [
        (new(@"^routes: (helper|port|old)=", RegexOptions.Compiled), null),
        (new(@"^routes: (done|backup): ", RegexOptions.Compiled), null),
        (new(@"^routes: note: .* is the household's helper", RegexOptions.Compiled), null),
        (new(@"^found R11's switchboard helper", RegexOptions.Compiled), null),
        (new(@"^the household's helper on 7926 is already there", RegexOptions.Compiled),
            "R11's switchboard helper already answers dial code 7926 on this DreamPi: Aether uses it and does not run a second helper."),
        (new(@"^our helper answers 7926 on", RegexOptions.Compiled),
            "Run the Aether Online helper as a service (aether-sbhelper), answering dial code 7926. It starts at boot and keeps itself up to date, never during a call or a game."),
        (new(@"^would: mkdir -p ", RegexOptions.Compiled), null),
        (new(@"^would: install -m \S+ \S+ \S+$", RegexOptions.Compiled), "Copy Aether's files to ~/aether-sbhelper."),
        (new(@"^companion page: the shared helper's own", RegexOptions.Compiled), null),
        (new(@"^companion page: off until", RegexOptions.Compiled),
            "The companion page starts once this DreamPi has a home-network address."),
        (new(@"^would write \S+aether-sbhelper\.service ", RegexOptions.Compiled), null),
        (new(@"^would write \S+aether-routes\.service and \S+aether-routes\.path", RegexOptions.Compiled),
            "Add a guard that puts the dial codes back at boot and whenever netlink.py rewrites its settings file."),
        (new(@"^would write \S+aether-routes\.timer and ", RegexOptions.Compiled),
            "Check the dial codes every 15 minutes; DreamPi is restarted only if one had to be put back and no call is up."),
        (new(@"^would change \S+ as above", RegexOptions.Compiled), null),
        (new(@"^would: systemctl (daemon-reload|enable|restart aether-sbhelper)", RegexOptions.Compiled), null),
        (new(@"^would: systemctl disable --now aether-sbhelper\.service", RegexOptions.Compiled),
            "Remove an earlier Aether helper service: one helper per household."),
        (new(@"^would: rm -f \S+aether-sbhelper\.service$", RegexOptions.Compiled), null),
        (new(@"^our earlier aether-sbhelper\.service is removed", RegexOptions.Compiled), null),
        (new(@"^would restart dreampi\.service if no call is up", RegexOptions.Compiled),
            "Restart DreamPi once so it reads the new dial codes, only if no call is up."),
        (new(@"^done\b", RegexOptions.Compiled), null),
        // online/service's PC installers (Windows, Linux, Mac)
        (new(@"^would copy sbhelper\.py and aether_service\.py to (.+)$", RegexOptions.Compiled), "Copy the helper's files to {1}."),
        (new(@"^would add \[server:7926\] -> \S+ to (.+?) \(", RegexOptions.Compiled),
            "Add dial code 7926 to {1}, pointing at the helper. A dated backup of the file is kept first."),
        (new(@"^would: Register-ScheduledTask '([^']+)'", RegexOptions.Compiled),
            "Start the helper when you log on to Windows (the scheduled task \"{1}\")."),
        (new(@"^would route 7926 in (.+):$", RegexOptions.Compiled), "Add dial code 7926 to {1}, pointing at the helper (other entries left as they are). A dated backup of the file is kept first."),
        (new(@"^would: (add|repoint) \[server:", RegexOptions.Compiled), null),
        (new(@"^(helper|port|old)=", RegexOptions.Compiled), null),
        (new(@"^would write \S+aether-sbhelper\.service$", RegexOptions.Compiled),
            "Run the helper as a service (aether-sbhelper) that starts at boot and keeps itself up to date, never during a call or a game."),
        (new(@"^would write \S+net\.aether\.sbhelper\.plist", RegexOptions.Compiled),
            "Start the helper when you log in (a launch agent) and keep it up to date, never during a call or a game."),
        (new(@"^would: (launchctl|chown) ", RegexOptions.Compiled), null),
    ];

    /// <summary>The plan in a dry run's output (stdout and stderr), and the refusal if the installer refused.</summary>
    public static SetupPlan Explain(string output, string error = "")
    {
        var p = new SetupPlan { Raw = (output + (error.Length > 0 ? "\n" + error : "")).Trim() };
        bool copied = false;
        foreach (var raw in output.Split('\n'))
        {
            string line = Prefix.Replace(raw.TrimEnd('\r').Trim(), "");
            if (line.Length == 0) continue;
            System.Text.RegularExpressions.Match m;
            if (line.StartsWith("routes: helper=shared", StringComparison.Ordinal) || line == "helper=shared") p.Shared = true;
            if (line.StartsWith("routes: unchanged:", StringComparison.Ordinal) || line.StartsWith("unchanged:", StringComparison.Ordinal))
            {
                p.RoutesInPlace = true;
                p.Steps.Add("The dial codes are already in DreamPi's settings: netlink_config.ini is not changed.");
                continue;
            }
            if ((m = Add.Match(line)).Success)
            {
                p.Steps.Add(m.Groups[1].Value == "7926"
                    ? $"Add dial code 7926 to DreamPi's settings (netlink_config.ini), pointing at the helper on {m.Groups[2].Value}. A dated backup of the file is kept first; nothing else in it changes."
                    : $"Add dial code {m.Groups[1].Value} (Aether's earlier number, for discs made with it), pointing at the same helper.");
                continue;
            }
            if ((m = Repoint.Match(line)).Success)
            {
                p.Steps.Add(m.Groups[1].Value == "199469"
                    ? $"Point Aether's earlier dial code 199469 at the same helper (it used port {m.Groups[2].Value}), for discs made with it."
                    : $"Point dial code {m.Groups[1].Value} at port {m.Groups[3].Value} (it used {m.Groups[2].Value}).");
                continue;
            }
            if ((m = Elsewhere.Match(line)).Success)
            {
                p.Refused = $"Your DreamPi already sends dial code 7926 to another server ({m.Groups[1].Value}, \"{m.Groups[2].Value}\"). " +
                            "Aether leaves that as it is, so nothing will be installed. Remove or change that entry in netlink_config.ini first if you want Aether's helper.";
                continue;
            }
            if ((m = NotOurs.Match(line)).Success)
            {
                p.Steps.Add($"Leave [{m.Groups[1].Value}] ({m.Groups[2].Value}) as it is: it is not Aether's.");
                continue;
            }
            if ((m = Page.Match(line)).Success)
            {
                p.PageUrl = m.Groups[1].Value + "/";
                p.Steps.Add($"Serve the companion page at {p.PageUrl} (on your home network only).");
                continue;
            }
            bool known = false;
            foreach (var (re, say) in Known)
            {
                if (!(m = re.Match(line)).Success) continue;
                known = true;
                if (say == null) break;
                if (say.StartsWith("Copy ", StringComparison.Ordinal) && say.EndsWith("aether-sbhelper.", StringComparison.Ordinal))
                {
                    if (copied) break;
                    copied = true;
                }
                string s = m.Groups.Count > 1 ? say.Replace("{1}", m.Groups[1].Value) : say;
                if (!p.Steps.Contains(s)) p.Steps.Add(s);
                break;
            }
            if (known) continue;
            if (line.StartsWith("would", StringComparison.Ordinal) || line.StartsWith("routes: would", StringComparison.Ordinal))
            {
                p.Unknown.Add(line);
                p.Steps.Add(line);
            }
        }
        if (p.Refused == null && error.Contains("goes to another host", StringComparison.Ordinal))
            p.Refused = "Your DreamPi already sends dial code 7926 to another server. Aether leaves that as it is, so nothing will be installed.";
        return p;
    }
}
