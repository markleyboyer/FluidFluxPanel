"""UMG widget helpers: the panel is built at runtime inside the live widget instance, so its Blueprint stays an empty
root. Widgets get engine-made unique names (new_object without a name); never pass a fixed name (see flux.uname)."""
import unreal

from . import config
from .flux import log

FONT = 9
BLACK = unreal.LinearColor(0.0, 0.0, 0.0, 1.0)
WHITE = unreal.LinearColor(1.0, 1.0, 1.0, 1.0)


def tip(w, text):
    if not text:
        return
    try:
        w.set_tool_tip_text(text)
    except Exception:
        try:
            w.set_editor_property('tool_tip_text', text)
        except Exception:
            pass


def font(w, prop='font', size=FONT):
    try:
        f = w.get_editor_property(prop); f.size = size; w.set_editor_property(prop, f)
    except Exception:
        pass


def scolor(c):
    s = unreal.SlateColor()
    try:
        s.set_editor_property('specified_color', c)
    except Exception:
        s = unreal.SlateColor(c)
    return s


def brush(tint=WHITE, draw='IMAGE', tex=None, margin=None, size=None):
    b = unreal.SlateBrush()
    b.set_editor_property('draw_as', getattr(unreal.SlateBrushDrawType, draw))
    b.set_editor_property('tint_color', scolor(tint))
    if tex:
        b.set_editor_property('resource_object', tex)
    if margin:
        b.set_editor_property('margin', margin)
    if size:   # UE 5.8: ImageSize is a DeprecateSlateVector2D (no ctor args; set x and y one by one)
        try:
            d = unreal.DeprecateSlateVector2D()
            d.set_editor_property('x', float(size[0])); d.set_editor_property('y', float(size[1]))
            b.set_editor_property('image_size', d)
        except Exception:
            try:
                b.set_editor_property('image_size', unreal.Vector2D(float(size[0]), float(size[1])))
            except Exception:
                pass
    return b


def setstyle(style, **kw):
    for k, v in kw.items():
        try:
            style.set_editor_property(k, v)
        except Exception:
            pass


def style_dark_button(b, pad=1.0):
    """Black flat button, white content, tight padding."""
    try:
        st = b.get_editor_property('widget_style')
        flat = brush(BLACK)
        hov = brush(unreal.LinearColor(0.12, 0.12, 0.12, 1.0))
        prs = brush(unreal.LinearColor(0.25, 0.25, 0.25, 1.0))
        setstyle(st, normal=flat, hovered=hov, pressed=prs, disabled=flat,
                 normal_padding=unreal.Margin(pad, 0, pad, 0), pressed_padding=unreal.Margin(pad, 0, pad, 0))
        b.set_editor_property('widget_style', st)
    except Exception as e:
        log('button style: %s' % e)
    try:
        b.set_color_and_opacity(WHITE)
    except Exception:
        pass


def style_spin(s, fill):
    """Flat white box, gray fill left of the value ending in a black bar, black text."""
    try:
        st = s.get_editor_property('widget_style')
        # explicit small image sizes: a brush's default 32x32 sets the box's MINIMUM size (tall rows)
        bg = brush(WHITE, size=(4, 4))
        if fill:
            fb_ = brush(WHITE, 'BOX', fill, unreal.Margin(0.0, 0.0, 3.0 / 16.0, 0.0), (16, 4))
        else:
            fb_ = brush(unreal.LinearColor(0.65, 0.65, 0.65, 1.0), size=(4, 4))
        setstyle(st, background_brush=bg, hovered_background_brush=bg, active_background_brush=bg,
                 active_fill_brush=fb_, hovered_fill_brush=fb_, inactive_fill_brush=fb_,
                 foreground_color=scolor(BLACK), text_padding=unreal.Margin(3.0, 1.0, 3.0, 1.0))
        s.set_editor_property('widget_style', st)
    except Exception as e:
        log('spin style: %s' % e)
    try:
        s.set_editor_property('foreground_color', scolor(BLACK))
    except Exception:
        pass


def slot_fill(slot, weight=1.0):
    try:
        slot.set_size(unreal.SlateChildSize(weight, unreal.SlateSizeRule.FILL))
    except Exception:
        pass


def slot_auto(slot):
    try:
        slot.set_size(unreal.SlateChildSize(1.0, unreal.SlateSizeRule.AUTOMATIC))
    except Exception:
        pass


def widget_tree(panel):
    """The live instance's WidgetTree (named WidgetTree_0 in instances, WidgetTree in the Blueprint)."""
    base = panel.get_path_name()
    for n in ('.WidgetTree_0', '.WidgetTree', ':WidgetTree'):
        o = unreal.find_object(None, base + n)
        if o:
            return o
    return None


class UI:
    """Creates widgets inside one live panel instance."""

    def __init__(self, panel):
        self.panel = panel
        self.outer = widget_tree(panel) or panel
        tex = config.FILL_TEX
        self.fill = unreal.load_asset(tex) if tex and unreal.EditorAssetLibrary.does_asset_exist(tex) else None

    def new(self, cls):
        return unreal.new_object(cls, self.outer)

    def add(self, parent, w, pad=1.0):
        slot = parent.add_child(w)
        try:
            slot.set_padding(unreal.Margin(pad, pad, pad, pad))
        except Exception:
            pass
        try:
            slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
        except Exception:
            pass
        return w

    def row(self, parent, pad=0.5):
        hb = self.new(unreal.HorizontalBox); self.add(parent, hb, pad)
        return hb

    def fixed(self, parent, w, h, child, pad=0.5):
        sb = self.new(unreal.SizeBox); sb.set_width_override(w); sb.set_height_override(h)
        self.add(parent, sb, pad); sb.add_child(child)
        return child

    def box(self, parent, width, child):
        sb = self.new(unreal.SizeBox); sb.set_width_override(width)
        self.add(parent, sb, 0.5); sb.add_child(child)
        return child

    def stretch(self, parent, min_width, child):
        """Column at least min_width wide that shares the spare row width (weight = min_width), so number columns reach
        the panel's right edge."""
        sb = self.new(unreal.SizeBox); sb.set_min_desired_width(min_width)
        slot = parent.add_child(sb)
        try:
            slot.set_padding(unreal.Margin(0.5, 0.5, 0.5, 0.5))
            slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
        except Exception:
            pass
        slot_fill(slot, float(min_width) / 50.0)
        sb.add_child(child)
        return child

    def text(self, s, tip_=None, size=FONT):
        t = self.new(unreal.TextBlock); t.set_text(s)
        try:
            f = t.get_editor_property('font'); f.size = size; t.set_font(f)
        except Exception:
            pass
        tip(t, tip_)
        return t

    def button(self, label, tip_):
        b = self.new(unreal.Button); b.add_child(self.text(label)); tip(b, tip_)
        return b

    def dark_button(self, label, tip_, size=FONT):
        b = self.new(unreal.Button)
        t = self.text(label, size=size)
        try:
            t.set_color_and_opacity(scolor(WHITE)); t.set_justification(unreal.TextJustify.CENTER)
        except Exception:
            pass
        b.add_child(t)
        try:
            s = b.get_child_at(0).slot
            s.set_padding(unreal.Margin(0, 0, 0, 0))
            s.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_CENTER)
            s.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
        except Exception:
            pass
        style_dark_button(b, 0.0); tip(b, tip_)
        return b

    def spin(self, lo, hi, slo, shi, delta, digits, tip_):
        s = self.new(unreal.SpinBox)
        s.set_min_value(lo); s.set_max_value(hi); s.set_min_slider_value(slo); s.set_max_slider_value(shi)
        for k, v in (('delta', delta), ('min_fractional_digits', digits), ('max_fractional_digits', digits)):
            try:
                s.set_editor_property(k, v)
            except Exception:
                pass
        font(s); style_spin(s, self.fill); tip(s, tip_)
        return s

    def combo(self, options, tip_):
        c = self.new(unreal.ComboBoxString)
        for o in options:
            c.add_option(o)
        font(c); tip(c, tip_)
        # white text on the closed box AND in the open list (the list rows default to black on black)
        try:
            c.set_editor_property('foreground_color', scolor(WHITE))
        except Exception:
            pass
        try:
            it = c.get_editor_property('item_style')
            setstyle(it, text_color=scolor(WHITE), selected_text_color=scolor(WHITE))
            c.set_editor_property('item_style', it)
        except Exception as e:
            log('combo item style: %s' % e)
        return c

    def hairline(self, parent, pad_top=6.0, pad_bottom=3.0):
        """A thin grey 1-pixel line across the panel, to separate sections."""
        img = self.new(unreal.Image)
        try:
            img.set_brush(brush(unreal.LinearColor(0.35, 0.35, 0.35, 1.0), size=(4, 1)))
        except Exception:
            pass
        sb = self.new(unreal.SizeBox); sb.set_height_override(1.0); sb.add_child(img)
        slot = parent.add_child(sb)
        try:
            slot.set_padding(unreal.Margin(0.0, pad_top, 0.0, pad_bottom))
            slot.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_FILL)
        except Exception:
            pass
        return sb

    def name_box(self, parent, text, tip_, width):
        e = self.new(unreal.EditableTextBox); e.set_text(text)
        try:
            es = e.get_editor_property('widget_style'); ts = es.get_editor_property('text_style')
            f = ts.get_editor_property('font'); f.size = FONT; ts.set_editor_property('font', f)
            es.set_editor_property('text_style', ts); e.set_editor_property('widget_style', es)
        except Exception:
            pass
        tip(e, tip_)
        self.box(parent, width, e)
        return e
