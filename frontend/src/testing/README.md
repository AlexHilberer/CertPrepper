# testing

Helpers shared by the test files; nothing here is part of the app bundle.

## Purpose

Fakes that several `*.test.js` files would otherwise copy.

## Where it fits

Only test files import from here (`import { memoryStorage } from '../../testing/memoryStorage.js'`). It is outside the four layers, so `architecture.test.js` does not apply its import rules to it.

## Files

| File | What it does |
|------|--------------|
| `memoryStorage.js` | `memoryStorage(initial?)`: a Map-backed Web Storage fake with `getItem`, `setItem`, `removeItem`, `length`, `key` and the raw `data` map. Values are stored as strings. |
| `draft.js` | `draft(overrides)`: a valid question draft for the draft conversion and validation tests. |
