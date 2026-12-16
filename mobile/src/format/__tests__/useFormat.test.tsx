import { renderHook } from "@testing-library/react-native";

import { providersWrapper } from "@/test/render";

import { useFormat } from "..";

test("useFormat binds the current language and the organisation's time zone", async () => {
  const { result } = await renderHook(() => useFormat("America/Regina"), {
    wrapper: providersWrapper({ locale: "fr-CA" }),
  });
  const f = result.current;
  expect(f.locale).toBe("fr-CA");
  expect(f.money("1017")).toBe("1 017,00 $");
  expect(f.spokenMoney("-1")).toBe("moins un dollar");
  expect(f.date(new Date("2026-11-08T03:30:00Z"))).toBe("7 nov. 2026");
  expect(f.time(new Date("2026-11-08T03:30:00Z"))).toBe("21 h 30");
  expect(f.percent("0.05")).toBe("5 %");
});
