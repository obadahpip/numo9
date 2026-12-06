/** Sample catalogue for the pricing tests (Q-01-T11/T13): the Playwright fixture, English. */
import fixture from "../../../e2e/web/fixtures/catalogue.json";
import type { Catalogue } from "../catalogue/types";

export const SAMPLE = fixture.en as unknown as Catalogue;
