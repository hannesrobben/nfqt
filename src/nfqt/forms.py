"""Forms generated from dataclass field metadata (GUI-E4).

The cores describe their settings as dataclasses whose fields carry UI metadata under
``field.metadata["ui"]`` (offaxisholo ``ui_meta``, nanofactorysystem ``ui_meta``, MIRA MI-98 — the
same keys in all three): ``label``, ``unit``, ``min``, ``max``, ``step``, ``decimals``, ``help``,
``section``, ``advanced``, ``choices``. :class:`ParamForm` builds one widget per field from that
metadata and the field type, groups the fields by ``section`` and returns a validated new config
object (``dataclasses.replace`` + ``validate()`` if the class has one).

Widgets: ``float`` → ``QDoubleSpinBox`` (unit as suffix), ``int`` → ``QSpinBox``, ``bool`` →
``QCheckBox``, ``choices`` / ``Enum`` → ``QComboBox``, ``str`` / ``Path`` → ``QLineEdit``,
``Optional[...]`` → the widget plus a "set" check box. Fields of other types (tuples, nested
configs, arrays) are shown read-only with their ``repr`` and keep their value.

Translation (Q11): with ``translation_context`` the labels, help texts and section titles go
through ``QCoreApplication.translate(translation_context, text)``; a GUI lists them for
``pyside6-lupdate`` with ``QT_TRANSLATE_NOOP(translation_context, text)`` (generated from
``field_ui``). Without it the texts are shown as written. The form's own texts ("General", the
"set" box of optional fields) are in the nfqt catalog.

Adapted from Deggsign ``design_fields.FieldSpec`` and Albameasure ``ParameterSections`` (colleague,
used with permission): the metadata lives on the core's own fields, not in a separate catalogue.
"""

from __future__ import annotations

import dataclasses
import enum
import math
import types
import typing
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget)

__all__ = ["UI_KEYS", "field_ui", "FieldEditor", "ParamForm"]

# Keys of ``metadata["ui"]`` understood here (same as the cores).
UI_KEYS = ("label", "unit", "min", "max", "step", "decimals", "help", "section", "advanced",
           "choices")

# Section of fields without ``section`` metadata (translated in the nfqt catalog).
_DEFAULT_SECTION = QT_TRANSLATE_NOOP("ParamForm", "General")


def field_ui(cls_or_instance: Any) -> dict[str, dict]:
    """Return ``{field name: ui metadata}`` for every dataclass field (empty dict if none).

    Metadata is read from ``metadata["ui"]``; for convenience, known keys placed directly in
    ``metadata`` are accepted too.
    """
    out = {}
    for f in dataclasses.fields(cls_or_instance):
        meta = dict(f.metadata.get("ui", {}) or {})
        for key in UI_KEYS:
            if key in f.metadata and key not in meta:
                meta[key] = f.metadata[key]
        out[f.name] = meta
    return out


def _resolve_types(cls: type) -> dict[str, Any]:
    try:
        return typing.get_type_hints(cls)
    except Exception:  # noqa: BLE001 - unresolved forward references: fall back to raw annotations
        return {f.name: f.type for f in dataclasses.fields(cls)}


def _unwrap_optional(tp: Any) -> tuple[Any, bool]:
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        if len(args) == 1 and len(typing.get_args(tp)) == 2:
            return args[0], True
    return tp, False


def _translate(context: str | None, text: str) -> str:
    """``text`` translated in ``context`` (unchanged without a context)."""
    return QCoreApplication.translate(context, text) if context else text


class FieldEditor(QWidget):
    """Editor of one field; ``value()`` returns a Python value, ``changed`` fires on edits.

    ``translation_context``: translate the help text (tool tip) in this context.
    """

    changed = Signal()

    def __init__(self, name: str, tp: Any, ui: Mapping[str, Any], value: Any,
                 parent: QWidget | None = None, *, translation_context: str | None = None):
        super().__init__(parent)
        self.name = name
        self.ui = dict(ui)
        self.base_type, self.optional = _unwrap_optional(tp)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.set_box: QCheckBox | None = None
        if self.optional:
            self.set_box = QCheckBox(self.tr("set"), self)
            self.set_box.toggled.connect(self._on_set_toggled)
            layout.addWidget(self.set_box)
        self.widget, self.kind = self._make_widget(value)
        layout.addWidget(self.widget, 1)
        if self.ui.get("help"):
            help_text = _translate(translation_context, str(self.ui["help"]))
            self.setToolTip(help_text)
            self.widget.setToolTip(help_text)
        self.set_value(value)

    # -- construction -----------------------------------------------------------------------
    def _make_widget(self, value: Any) -> tuple[QWidget, str]:
        tp, ui = self.base_type, self.ui
        choices = ui.get("choices")
        if choices is None and isinstance(tp, type) and issubclass(tp, enum.Enum):
            choices = list(tp)
        if choices is not None:
            box = QComboBox(self)
            for choice in choices:
                label = choice.value if isinstance(choice, enum.Enum) else choice
                box.addItem(str(label), choice)
            box.currentIndexChanged.connect(self.changed)
            return box, "choice"
        if tp is bool:
            box = QCheckBox(self)
            box.toggled.connect(self.changed)
            return box, "bool"
        if tp is int:
            box = QSpinBox(self)
            box.setRange(int(ui.get("min", -2**31)), int(ui.get("max", 2**31 - 1)))
            box.setSingleStep(int(ui.get("step", 1)))
            if ui.get("unit"):
                box.setSuffix(f" {ui['unit']}")
            box.valueChanged.connect(self.changed)
            return box, "int"
        if tp is float:
            box = QDoubleSpinBox(self)
            decimals = int(ui.get("decimals", 6))
            box.setDecimals(decimals)
            box.setRange(float(ui.get("min", -1e12)), float(ui.get("max", 1e12)))
            box.setSingleStep(float(ui.get("step", 10 ** -min(decimals, 3))))
            if ui.get("unit"):
                box.setSuffix(f" {ui['unit']}")
            box.valueChanged.connect(self.changed)
            return box, "float"
        if tp in (str, Path):
            edit = QLineEdit(self)
            edit.editingFinished.connect(self.changed)
            return edit, "path" if tp is Path else "str"
        label = QLabel(self)
        label.setTextInteractionFlags(label.textInteractionFlags())
        return label, "readonly"

    def _on_set_toggled(self, checked: bool) -> None:
        self.widget.setEnabled(checked)
        self.changed.emit()

    # -- value access -----------------------------------------------------------------------
    def set_value(self, value: Any) -> None:
        """Show ``value`` without emitting ``changed``."""
        self.blockSignals(True)
        self.widget.blockSignals(True)
        try:
            self._raw = value
            if self.set_box is not None:
                self.set_box.blockSignals(True)
                self.set_box.setChecked(value is not None)
                self.set_box.blockSignals(False)
                self.widget.setEnabled(value is not None)
            if value is None and self.kind != "readonly":
                return
            if self.kind == "choice":
                index = next((i for i in range(self.widget.count())
                              if self.widget.itemData(i) == value), -1)
                if index < 0:  # value not among the choices: show it, keep it selectable
                    self.widget.addItem(str(value), value)
                    index = self.widget.count() - 1
                self.widget.setCurrentIndex(index)
            elif self.kind == "bool":
                self.widget.setChecked(bool(value))
            elif self.kind == "int":
                self.widget.setValue(int(value))
            elif self.kind == "float":
                v = float(value)
                if math.isfinite(v):
                    self.widget.setValue(v)
            elif self.kind in ("str", "path"):
                self.widget.setText("" if value is None else str(value))
            else:
                self.widget.setText(repr(value))
        finally:
            self.widget.blockSignals(False)
            self.blockSignals(False)

    def value(self) -> Any:
        """The edited value (None when an optional field is not set)."""
        if self.set_box is not None and not self.set_box.isChecked():
            return None
        if self.kind == "choice":
            return self.widget.currentData()
        if self.kind == "bool":
            return self.widget.isChecked()
        if self.kind in ("int", "float"):
            return self.widget.value()
        if self.kind == "str":
            return self.widget.text()
        if self.kind == "path":
            return Path(self.widget.text())
        return self._raw


class ParamForm(QWidget):
    """A form for one dataclass type, grouped by the ``section`` metadata.

    Parameters
    ----------
    config_type : type
        A dataclass.
    value : instance, optional
        Initial value (default: ``config_type()``).
    sections : mapping of str to sequence of str, optional
        Explicit grouping ``{section: [field, ...]}``; default from the metadata, in field order.
    show_advanced : bool
        Show fields with ``advanced=True`` (default False: they keep their value hidden).
    exclude : sequence of str
        Fields not shown (their value is kept).
    translation_context : str, optional
        Translate labels, help texts and section titles with
        ``QCoreApplication.translate(translation_context, text)`` (e.g. ``"fields"``). Default:
        shown as written.

    Signals
    -------
    changed(object)
        A new, validated config object after an edit.
    invalid(str)
        The validation message when an edit gives an invalid config (the old value stays).
    """

    changed = Signal(object)
    invalid = Signal(str)

    def __init__(self, config_type: type, value: Any = None, *,
                 sections: Mapping[str, Sequence[str]] | None = None, show_advanced: bool = False,
                 exclude: Sequence[str] = (), parent: QWidget | None = None,
                 translation_context: str | None = None):
        super().__init__(parent)
        if not dataclasses.is_dataclass(config_type):
            raise TypeError("ParamForm needs a dataclass type")
        self.config_type = config_type
        self.translation_context = translation_context
        self._value = config_type() if value is None else value
        self.editors: dict[str, FieldEditor] = {}
        self.last_error: str | None = None
        ui = field_ui(config_type)
        hints = _resolve_types(config_type)
        names = [f.name for f in dataclasses.fields(config_type)
                 if f.init and f.name not in set(exclude)
                 and (show_advanced or not ui[f.name].get("advanced", False))]
        if sections is None:
            grouped: dict[str, list[str]] = {}
            for name in names:
                grouped.setdefault(str(ui[name].get("section") or _DEFAULT_SECTION), []).append(name)
        else:
            grouped = {s: [n for n in fields_ if n in names] for s, fields_ in sections.items()}
        outer = QVBoxLayout(self)
        for section, members in grouped.items():
            if not members:
                continue
            title = (QCoreApplication.translate("ParamForm", section)
                     if section == _DEFAULT_SECTION else _translate(translation_context, section))
            box = QGroupBox(title, self)
            form = QFormLayout(box)
            for name in members:
                meta = ui[name]
                editor = FieldEditor(name, hints.get(name, Any), meta, getattr(self._value, name),
                                     box, translation_context=translation_context)
                editor.changed.connect(self._on_edit)
                label = str(meta.get("label") or name.replace("_", " "))
                form.addRow(_translate(translation_context, label), editor)
                self.editors[name] = editor
            outer.addWidget(box)
        outer.addStretch(1)

    def value(self) -> Any:
        """The last valid config object."""
        return self._value

    def set_value(self, config: Any) -> None:
        """Show ``config`` (no signal)."""
        self._value = config
        for name, editor in self.editors.items():
            editor.set_value(getattr(config, name))

    def candidate(self) -> Any:
        """Build and validate a config from the editors; raises on invalid input."""
        updates = {name: editor.value() for name, editor in self.editors.items()}
        config = dataclasses.replace(self._value, **updates)
        validate = getattr(config, "validate", None)
        if callable(validate):
            validate()
        return config

    def _on_edit(self) -> None:
        try:
            config = self.candidate()
        except Exception as exc:  # noqa: BLE001 - validation errors of the core
            self.last_error = str(exc)
            self.invalid.emit(self.last_error)
            return
        self.last_error = None
        self._value = config
        self.changed.emit(config)
