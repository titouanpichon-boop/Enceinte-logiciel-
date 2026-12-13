using System.Runtime.InteropServices;

namespace AudioSwitch;

/// <summary>Raccourci clavier global (RegisterHotKey), reçu par une fenêtre invisible.</summary>
public sealed class HotkeyManager : NativeWindow, IDisposable
{
    private const int WM_HOTKEY = 0x0312;
    private const uint MOD_ALT = 0x1, MOD_CONTROL = 0x2, MOD_SHIFT = 0x4, MOD_WIN = 0x8, MOD_NOREPEAT = 0x4000;
    private const int HotkeyId = 0xA5;
    private bool _registered;

    public event Action? Pressed;

    public HotkeyManager()
    {
        // Fenêtre « message-only » : jamais affichée.
        CreateHandle(new CreateParams { Parent = new IntPtr(-3) });
    }

    /// <summary>Enregistre le raccourci. Texte vide = aucun raccourci (renvoie true).</summary>
    public bool Register(string? text)
    {
        Unregister();
        if (string.IsNullOrWhiteSpace(text)) return true;
        if (!TryParse(text, out uint mods, out Keys key)) return false;
        _registered = RegisterHotKey(Handle, HotkeyId, mods | MOD_NOREPEAT, (uint)key);
        return _registered;
    }

    public void Unregister()
    {
        if (_registered) UnregisterHotKey(Handle, HotkeyId);
        _registered = false;
    }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == WM_HOTKEY && m.WParam.ToInt32() == HotkeyId)
            Pressed?.Invoke();
        base.WndProc(ref m);
    }

    public void Dispose()
    {
        Unregister();
        DestroyHandle();
    }

    /// <summary>Lit un texte du type « Ctrl+Alt+H ».</summary>
    public static bool TryParse(string text, out uint mods, out Keys key)
    {
        mods = 0;
        key = Keys.None;
        foreach (var raw in text.Split('+', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            switch (raw.ToLowerInvariant())
            {
                case "ctrl": case "control": case "ctl": mods |= MOD_CONTROL; break;
                case "alt": mods |= MOD_ALT; break;
                case "shift": case "maj": mods |= MOD_SHIFT; break;
                case "win": case "windows": mods |= MOD_WIN; break;
                default:
                    if (key != Keys.None) return false;
                    string name = raw.Length == 1 && char.IsDigit(raw[0]) ? "D" + raw : raw;
                    if (!Enum.TryParse(name, true, out key) || IsModifierKey(key)) return false;
                    break;
            }
        }
        if (key == Keys.None) return false;
        // Une touche seule n'est acceptée que pour F1…F24.
        return mods != 0 || (key >= Keys.F1 && key <= Keys.F24);
    }

    /// <summary>Transforme une touche pressée (KeyEventArgs.KeyData) en texte « Ctrl+Alt+H ».</summary>
    public static string? Format(Keys keyData)
    {
        Keys key = keyData & Keys.KeyCode;
        if (key == Keys.None || IsModifierKey(key)) return null;

        var parts = new List<string>();
        if (keyData.HasFlag(Keys.Control)) parts.Add("Ctrl");
        if (keyData.HasFlag(Keys.Alt)) parts.Add("Alt");
        if (keyData.HasFlag(Keys.Shift)) parts.Add("Shift");
        parts.Add(key is >= Keys.D0 and <= Keys.D9 ? ((char)('0' + (key - Keys.D0))).ToString() : key.ToString());
        string text = string.Join("+", parts);
        return TryParse(text, out _, out _) ? text : null;
    }

    private static bool IsModifierKey(Keys k) => k is Keys.ControlKey or Keys.LControlKey or Keys.RControlKey
        or Keys.ShiftKey or Keys.LShiftKey or Keys.RShiftKey or Keys.Menu or Keys.LMenu or Keys.RMenu
        or Keys.LWin or Keys.RWin or Keys.Control or Keys.Shift or Keys.Alt;

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool UnregisterHotKey(IntPtr hWnd, int id);
}
