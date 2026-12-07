import { keepPseudoLocalised, pseudoLocaliseDom, pseudoText } from "./pseudoDom";

describe("pseudo-localised rendering (X-01-T18)", () => {
  it("accents, brackets and lengthens text by about 30 %", () => {
    const out = pseudoText("Save settings");
    expect(out.startsWith("[Šáṽé šéţţîñĝš ~~~~]")).toBe(true);
    expect(out.length).toBeGreaterThanOrEqual(Math.ceil("Save settings".length * 1.3));
    expect(pseudoText(out)).toBe(out); // idempotent
    expect(pseudoText("1 234,56")).toBe("1 234,56"); // no letters: unchanged
  });

  it("rewrites every text node, not scripts, and follows re-renders", async () => {
    document.body.innerHTML =
      "<div id='root'><button>Save</button><p>Due <b>today</b></p><script>x</script></div>";
    const root = document.getElementById("root")!;
    pseudoLocaliseDom(root);
    expect(root.querySelector("button")!.textContent).toMatch(/^\[Šáṽé ~+\]/);
    expect(root.querySelector("b")!.textContent).toMatch(/^\[ţöðáý ~+\]/);
    expect(root.querySelector("script")!.textContent).toBe("x");

    const stop = keepPseudoLocalised(root);
    root.querySelector("button")!.textContent = "Cancel";
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(root.querySelector("button")!.textContent).toMatch(/^\[Çáñçéļ ~+\]/);
    stop();
  });
});
