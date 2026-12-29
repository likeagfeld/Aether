// Aether Card Manager, GPL-3.0-or-later.
// The progress of a long operation: the step, its files, whether it can be cancelled, and the time left when that can be measured.
using System.Diagnostics;

namespace VibeMenuCardManager.Core.Card;

public sealed record WorkProgress(string Step, int Done, int Total, string Current, bool CanCancel, TimeSpan? Eta)
{
    /// <summary>The line shown, such as "Copying Aether to the card · 3 of 12 · aether/ART.PAK · about 20 s left".</summary>
    public string Text
    {
        get
        {
            var parts = new List<string> { Step };
            if (Total > 0) parts.Add($"{Done} of {Total}");
            if (Current != "") parts.Add(Current);
            if (Eta is TimeSpan e) parts.Add(e.TotalSeconds < 60 ? $"about {Math.Max(1, (int)Math.Ceiling(e.TotalSeconds))} s left"
                                                                 : $"about {(int)Math.Ceiling(e.TotalMinutes)} min left");
            return string.Join(" · ", parts);
        }
    }
}

/// <summary>Turns the calls of one worker thread into reports.</summary>
public sealed class ProgressMeter(Action<WorkProgress>? sink)
{
    readonly Stopwatch _sw = new();
    string _step = "";
    int _done, _total;
    bool _cancel = true;

    public WorkProgress? Last { get; private set; }

    /// <summary>Starts a step. `total` is 0 when its items cannot be counted; `canCancel` must be false while a stop would
    /// do harm.</summary>
    public void Step(string name, int total = 0, bool canCancel = true)
    {
        (_step, _total, _done, _cancel) = (name, total, 0, canCancel);
        _sw.Restart();
        Emit("");
    }

    /// <summary>Starts an item.</summary>
    public void Item(string current) => Emit(current);

    /// <summary>Finishes an item.</summary>
    public void Done(string current = "")
    {
        _done++;
        Emit(current);
    }

    void Emit(string current)
    {
        TimeSpan? eta = null;
        if (_total > 0 && _done >= 2 && _done < _total && _sw.Elapsed.TotalSeconds >= 1)
            eta = TimeSpan.FromTicks(_sw.Elapsed.Ticks / _done * (_total - _done));
        Last = new WorkProgress(_step, Math.Min(_done, _total > 0 ? _total : _done), _total, current, _cancel, eta);
        sink?.Invoke(Last);
    }
}
