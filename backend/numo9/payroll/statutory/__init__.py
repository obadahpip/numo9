"""Statutory payroll calculations (N-04, ADR-0016).

CPP / CPP2, EI, QPP / QPP2, QPIP and federal and provincial income tax per CRA T4127 Option 1, as
pure functions over the DTOs of ``dto``; ``inputs.assemble(run, line)`` does all the reading and
``engine.calculate_line(inputs, constants)`` all the computing. Every figure comes from the
edition's ``PayrollConstants`` (N-01) — never from code.
"""
