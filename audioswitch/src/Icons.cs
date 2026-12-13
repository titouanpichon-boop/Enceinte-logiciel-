using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;

namespace AudioSwitch;

/// <summary>Icônes dessinées par le programme : enceinte sur fond bleu, casque sur fond vert.</summary>
public static class AppIcons
{
    public static readonly Icon Speakers = Make(headset: false);
    public static readonly Icon Headset = Make(headset: true);

    public static Icon For(AudioMode mode) => mode == AudioMode.Headset ? Headset : Speakers;

    private static Icon Make(bool headset)
    {
        int size = Math.Max(16, SystemInformation.SmallIconSize.Width);
        using var bmp = new Bitmap(size, size);
        using (var g = Graphics.FromImage(bmp))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.Clear(Color.Transparent);
            g.ScaleTransform(size / 32f, size / 32f); // on dessine sur une grille 32×32

            var background = headset ? Color.FromArgb(34, 150, 70) : Color.FromArgb(0, 110, 200);
            using (var bg = new SolidBrush(background))
            using (var path = RoundedRect(new RectangleF(0.5f, 0.5f, 31, 31), 7))
                g.FillPath(bg, path);

            using var white = new SolidBrush(Color.White);
            using var pen = new Pen(Color.White, 2.6f) { StartCap = LineCap.Round, EndCap = LineCap.Round };

            if (!headset)
            {
                g.FillRectangle(white, 5, 12, 5, 8);
                g.FillPolygon(white, new PointF[] { new(9, 12), new(16, 6), new(16, 26), new(9, 20) });
                g.DrawArc(pen, 14, 11, 8, 10, -55, 110);
                g.DrawArc(pen, 14, 6.5f, 14, 19, -55, 110);
            }
            else
            {
                g.DrawArc(pen, 7, 5, 18, 20, 180, 180);       // arceau
                using (var left = RoundedRect(new RectangleF(4.5f, 14, 7, 11), 2.5f))
                    g.FillPath(white, left);                    // écouteur gauche
                using (var right = RoundedRect(new RectangleF(20.5f, 14, 7, 11), 2.5f))
                    g.FillPath(white, right);                   // écouteur droit
                using var thin = new Pen(Color.White, 2f) { StartCap = LineCap.Round, EndCap = LineCap.Round };
                g.DrawBezier(thin, 8, 24, 8, 28, 11, 28.5f, 15, 28.5f); // perche du micro
                g.FillEllipse(white, 14, 26.5f, 4.5f, 4);
            }
        }

        IntPtr hIcon = bmp.GetHicon();
        try
        {
            using var temp = Icon.FromHandle(hIcon);
            return (Icon)temp.Clone();
        }
        finally { DestroyIcon(hIcon); }
    }

    private static GraphicsPath RoundedRect(RectangleF r, float radius)
    {
        float d = radius * 2;
        var p = new GraphicsPath();
        p.AddArc(r.X, r.Y, d, d, 180, 90);
        p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
        p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
        p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
        p.CloseFigure();
        return p;
    }

    [DllImport("user32.dll")]
    private static extern bool DestroyIcon(IntPtr hIcon);
}
