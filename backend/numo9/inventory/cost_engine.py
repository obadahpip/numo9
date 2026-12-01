"""The cost machine (H-05, ADR-0011 §2): pure ``Decimal`` arithmetic of moving average and FIFO.

One small state machine per costing scope (an item, or an item at a location), used both by the
live costing of each movement (``numo9.inventory.costing``) and by the deterministic replay of
an item's history (``numo9.inventory.recalc``) — so the two can never disagree.

``AverageState`` — quantity ``qty``, value ``value`` (the inventory value, to the cent) and the
last known cost:

- ``receive(ref, q, total)`` — ``qty + q``, ``value + total``: the average becomes
  ``value ÷ qty`` = (old_qty × old_avg + rcpt_qty × rcpt_cost) ÷ (old_qty + rcpt_qty);
- ``issue(ref, q)`` — ``q × average`` to the cent; the whole quantity takes the whole value;
- beyond what is on hand (back-ordering), the uncovered quantity is valued at the **last known
  cost** and kept as a ``Backorder`` of that issue; the next receipt **fills** back-orders first,
  oldest first: each ``Fill`` says how much the issue's cost changes (receipt cost − provisional);
- ``value_event(ref, amount)`` — value without quantity (landed cost on hand);
- ``reverse_issue`` / ``reverse_receipt`` — a reversal at minus the reversed movement's effective
  cost.

``FifoState`` — ordered ``Layer`` s (one per receipt, oldest first); an issue consumes the oldest
open layer first, crossing layers (``LayerTake`` breakdown), its cost being the values taken;
back-orders as above (last known cost = the latest receipt's unit cost). Reversing a receipt takes
its own layer first, then the oldest.

Every operation returns an ``Outcome``: the movement's total (signed: + in, − out), the layers
taken, the back-order fills and the state before (for "Why this cost?").
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

ZERO = Decimal(0)
CENT = Decimal("0.01")
COST_QUANTUM = Decimal("0.000001")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def per_unit(value: Decimal, qty: Decimal) -> Decimal:
    """value ÷ qty to 6 decimals (half up), never negative; 0 without quantity."""
    if qty <= 0:
        return ZERO
    return max(ZERO, (Decimal(value) / Decimal(qty)).quantize(COST_QUANTUM, ROUND_HALF_UP))


def share(value: Decimal, part: Decimal, whole: Decimal) -> Decimal:
    """``value`` × part ÷ whole to the cent; the whole takes the whole value."""
    if part == whole:
        return Decimal(value)
    return money(Decimal(value) * Decimal(part) / Decimal(whole))


def ref_id(ref: Any) -> Any:
    """A movement reference as stored: its id (a movement, or a pending one once saved)."""
    return getattr(ref, "pk", ref)


@dataclass
class Backorder:
    """An issue's quantity not yet covered by a receipt, at its provisional value (> 0)."""

    ref: Any
    qty: Decimal
    value: Decimal


@dataclass(frozen=True)
class Fill:
    """A receipt covering ``qty`` of the back-ordered issue ``ref``: valued ``provisional``
    when issued, ``actual`` at the receipt's cost. The issue's cost rises by actual −
    provisional, so the inventory value changes by ``correction`` = provisional − actual."""

    ref: Any
    qty: Decimal
    provisional: Decimal
    actual: Decimal

    @property
    def correction(self) -> Decimal:
        return self.provisional - self.actual


@dataclass
class Layer:
    """A FIFO layer: what is left of one receipt (``qty`` 0 with a value: value-only layer)."""

    ref: Any
    date: Any
    qty_in: Decimal
    qty: Decimal
    value: Decimal

    @property
    def unit_cost(self) -> Decimal:
        return per_unit(self.value, self.qty) if self.qty > 0 else ZERO


@dataclass(frozen=True)
class LayerTake:
    ref: Any
    date: Any
    qty: Decimal
    value: Decimal

    @property
    def unit_cost(self) -> Decimal:
        return per_unit(self.value, self.qty)


@dataclass
class Outcome:
    total: Decimal
    takes: list[LayerTake] = field(default_factory=list)
    fills: list[Fill] = field(default_factory=list)
    qty_before: Decimal = ZERO
    value_before: Decimal = ZERO
    unit_before: Decimal = ZERO
    backordered: Decimal = ZERO

    def unit(self, qty: Decimal) -> Decimal:
        return per_unit(abs(self.total), abs(qty)) if qty else ZERO


class _Base:
    qty: Decimal
    last_cost: Decimal
    backorders: list[Backorder]

    method = ""

    @property
    def valuation(self) -> Decimal:  # pragma: no cover — overridden
        raise NotImplementedError

    def _fill(self, ref: Any, q: Decimal, total: Decimal) -> tuple[list[Fill], Decimal, Decimal]:
        """Fill back-orders oldest first with ``q`` received at ``total``; returns the fills,
        the quantity left and the value left for it."""
        fills: list[Fill] = []
        remaining, left = Decimal(q), Decimal(total)
        while self.backorders and remaining > 0:
            order = self.backorders[0]
            take = min(order.qty, remaining)
            provisional = share(order.value, take, order.qty)
            actual = left if take == remaining else money(take * Decimal(total) / Decimal(q))
            fills.append(Fill(order.ref, take, provisional, actual))
            order.qty -= take
            order.value -= provisional
            if order.qty == 0:
                self.backorders.pop(0)
            remaining -= take
            left -= actual
        return fills, remaining, left

    def _backorder(self, ref: Any, qty: Decimal) -> Decimal:
        value = money(qty * self.last_cost)
        self.backorders.append(Backorder(ref, qty, value))
        return value

    def _cancel_backorder(self, ref: Any, q: Decimal) -> tuple[Decimal, Decimal]:
        """A reversed issue's outstanding back-order goes away: (qty, value) cancelled."""
        key = ref_id(ref)
        for order in list(self.backorders):
            if ref_id(order.ref) == key:
                take = min(order.qty, q)
                value = share(order.value, take, order.qty)
                order.qty -= take
                order.value -= value
                if order.qty == 0:
                    self.backorders.remove(order)
                return take, value
        return ZERO, ZERO


class AverageState(_Base):
    """Moving weighted average (module docstring)."""

    method = "average"

    def __init__(
        self,
        qty: Decimal = ZERO,
        value: Decimal = ZERO,
        last_cost: Decimal = ZERO,
        backorders: list[Backorder] | None = None,
    ) -> None:
        self.qty = Decimal(qty)
        self.value = Decimal(value)
        self.last_cost = Decimal(last_cost)
        self.backorders = list(backorders or [])

    @property
    def average(self) -> Decimal:
        return per_unit(self.value, self.qty) if self.qty > 0 else self.last_cost

    @property
    def valuation(self) -> Decimal:
        return self.value

    def _before(self) -> Outcome:
        return Outcome(ZERO, qty_before=self.qty, value_before=self.value, unit_before=self.average)

    def _settle(self) -> None:
        if self.qty > 0 and self.value >= 0:
            self.last_cost = per_unit(self.value, self.qty)

    def quote_issue(self) -> Decimal:
        return self.average

    def quote_receipt(self) -> Decimal:
        return self.average

    def issue(self, ref: Any, q: Decimal) -> Outcome:
        out = self._before()
        if self.qty > 0:
            self.last_cost = self.average
        covered = min(Decimal(q), max(self.qty, ZERO))
        if covered > 0:
            taken = self.value if covered == self.qty else money(covered * self.average)
        else:
            taken = ZERO
        uncovered = Decimal(q) - covered
        if uncovered > 0:
            taken += self._backorder(ref, uncovered)
            out.backordered = uncovered
        self.qty -= Decimal(q)
        self.value -= taken
        out.total = -taken
        return out

    def receive(self, ref: Any, q: Decimal, total: Decimal) -> Outcome:
        out = self._before()
        fills, _remaining, _left = self._fill(ref, Decimal(q), Decimal(total))
        self.qty += Decimal(q)
        self.value += Decimal(total) + sum((f.correction for f in fills), ZERO)
        if self.qty <= 0 and q:
            self.last_cost = per_unit(Decimal(total), Decimal(q))
        self._settle()
        out.total = Decimal(total)
        out.fills = fills
        return out

    def value_event(self, ref: Any, amount: Decimal) -> Outcome:
        out = self._before()
        self.value += Decimal(amount)
        self._settle()
        out.total = Decimal(amount)
        return out

    def reverse_issue(self, ref: Any, q: Decimal, expected: Decimal) -> Outcome:
        out = self._before()
        self._cancel_backorder(ref, Decimal(q))
        self.qty += Decimal(q)
        self.value += Decimal(expected)
        self._settle()
        out.total = Decimal(expected)
        return out

    def reverse_receipt(self, ref: Any, q: Decimal, expected: Decimal) -> Outcome:
        out = self._before()
        self.qty -= Decimal(q)
        self.value += Decimal(expected)
        self._settle()
        out.total = Decimal(expected)
        return out


class FifoState(_Base):
    """FIFO layers (module docstring)."""

    method = "fifo"

    def __init__(
        self,
        layers: list[Layer] | None = None,
        last_cost: Decimal = ZERO,
        backorders: list[Backorder] | None = None,
    ) -> None:
        self.layers = list(layers or [])
        self.last_cost = Decimal(last_cost)
        self.backorders = list(backorders or [])

    @property
    def qty(self) -> Decimal:
        return sum((layer.qty for layer in self.layers), ZERO) - sum(
            (order.qty for order in self.backorders), ZERO
        )

    @qty.setter
    def qty(self, value: Decimal) -> None:  # pragma: no cover — derived
        raise AttributeError("FIFO quantity is derived from its layers")

    @property
    def valuation(self) -> Decimal:
        return sum((layer.value for layer in self.layers), ZERO) - sum(
            (order.value for order in self.backorders), ZERO
        )

    @property
    def average(self) -> Decimal:
        on_hand = sum((layer.qty for layer in self.layers), ZERO)
        if on_hand > 0:
            return per_unit(sum((layer.value for layer in self.layers), ZERO), on_hand)
        return self.last_cost

    def _before(self) -> Outcome:
        head = next((layer for layer in self.layers if layer.qty > 0), None)
        return Outcome(
            ZERO,
            qty_before=self.qty,
            value_before=self.valuation,
            unit_before=head.unit_cost if head else self.last_cost,
        )

    def quote_issue(self) -> Decimal:
        head = next((layer for layer in self.layers if layer.qty > 0), None)
        return head.unit_cost if head else self.last_cost

    def quote_receipt(self) -> Decimal:
        return self.last_cost

    def _consume(self, need: Decimal, first: Any = None) -> tuple[list[LayerTake], Decimal]:
        """Take ``need`` from the layers (``first``'s own layer first, then oldest first);
        returns the takes and the quantity not covered."""
        takes: list[LayerTake] = []
        order = list(self.layers)
        if first is not None:
            key = ref_id(first)
            own = [layer for layer in order if ref_id(layer.ref) == key]
            order = own + [layer for layer in order if ref_id(layer.ref) != key]
        for layer in order:
            if need <= 0:
                break
            if layer.qty == 0:  # a value-only layer goes with the next issue
                if layer.value:
                    takes.append(LayerTake(layer.ref, layer.date, ZERO, layer.value))
                layer.value = ZERO
                continue
            take = min(layer.qty, need)
            value = share(layer.value, take, layer.qty)
            takes.append(LayerTake(layer.ref, layer.date, take, value))
            layer.qty -= take
            layer.value -= value
            need -= take
        self.layers = [layer for layer in self.layers if layer.qty > 0 or layer.value != 0]
        return takes, need

    def issue(self, ref: Any, q: Decimal) -> Outcome:
        out = self._before()
        takes, uncovered = self._consume(Decimal(q))
        taken = sum((t.value for t in takes), ZERO)
        if uncovered > 0:
            taken += self._backorder(ref, uncovered)
            out.backordered = uncovered
        out.total = -taken
        out.takes = takes
        return out

    def _layer(self, ref: Any, date: Any, q: Decimal, value: Decimal) -> None:
        if q > 0:
            self.layers.append(Layer(ref, date, q, q, value))
        elif value != 0:
            self._value_to_newest(ref, value)

    def _value_to_newest(self, ref: Any, amount: Decimal) -> None:
        key = ref_id(ref)
        own = next((x for x in self.layers if ref_id(x.ref) == key and x.qty > 0), None)
        target = own or next((x for x in reversed(self.layers) if x.qty > 0), None)
        if target is not None:
            target.value += amount
        else:
            self.layers.append(Layer(ref, None, ZERO, ZERO, Decimal(amount)))

    def receive(self, ref: Any, q: Decimal, total: Decimal, date: Any = None) -> Outcome:
        out = self._before()
        fills, remaining, left = self._fill(ref, Decimal(q), Decimal(total))
        self._layer(ref, date, remaining, left)
        if q:
            self.last_cost = per_unit(Decimal(total), Decimal(q))
        out.total = Decimal(total)
        out.fills = fills
        return out

    def value_event(self, ref: Any, amount: Decimal) -> Outcome:
        out = self._before()
        self._value_to_newest(ref, Decimal(amount))
        out.total = Decimal(amount)
        return out

    def reverse_issue(self, ref: Any, q: Decimal, expected: Decimal, date: Any = None) -> Outcome:
        out = self._before()
        cancelled, value = self._cancel_backorder(ref, Decimal(q))
        self._layer(ref, date, Decimal(q) - cancelled, Decimal(expected) - value)
        out.total = Decimal(expected)
        return out

    def reverse_receipt(self, ref: Any, q: Decimal, expected: Decimal) -> Outcome:
        """Take the reversed receipt's own layer first; the movement's cost is what the layers
        give (the caller corrects the difference with the fixed reversal value)."""
        out = self._before()
        takes, uncovered = self._consume(Decimal(q), first=ref)
        taken = sum((t.value for t in takes), ZERO)
        if uncovered > 0:
            taken += self._backorder(ref, uncovered)
            out.backordered = uncovered
        out.total = -taken
        out.takes = takes
        return out


CostState = AverageState | FifoState


def new_state(method: str, qty: Decimal = ZERO, value: Decimal = ZERO) -> CostState:
    """A scope's opening state: moving average, or FIFO with one opening layer (a setting
    change, ADR-0011 §1)."""
    last = per_unit(value, qty) if qty > 0 else ZERO
    if method == "fifo":
        state = FifoState(last_cost=last)
        if qty > 0:
            state.layers.append(Layer(None, None, Decimal(qty), Decimal(qty), Decimal(value)))
        elif qty < 0:
            state.backorders.append(Backorder(None, -Decimal(qty), -Decimal(value)))
        elif value:
            state.layers.append(Layer(None, None, ZERO, ZERO, Decimal(value)))
        return state
    return AverageState(Decimal(qty), Decimal(value), last)
