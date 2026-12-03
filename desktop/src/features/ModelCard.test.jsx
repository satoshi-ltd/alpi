import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

vi.mock("@tauri-apps/api/core", () => ({ invoke: vi.fn(async () => []) }));

import { modelFacts, modelFactsLine, priceLabel } from "../../../common/modelFacts.mjs";
import { MODEL_CATALOG } from "../../../common/modelCatalog.mjs";
import DsModelPicker, { CARD_HOVER_MS } from "../primitives/ModelPicker.jsx";
import ModelCard from "./ModelCard.jsx";

afterEach(() => vi.restoreAllMocks());

const values = (id, provider) => Object.fromEntries(modelFacts(id, provider).map((r) => [r.key, r.value]));

describe("model facts from the bundled catalog", () => {
  it("gives provider, model, context, input and price for an OpenRouter model", () => {
    const entry = MODEL_CATALOG["openrouter/deepseek/deepseek-v4-pro-0813"];
    const facts = values("openrouter/deepseek/deepseek-v4-pro-0813");
    expect(facts.provider).toBe("OpenRouter");
    expect(facts.model).toBe("deepseek-v4-pro-0813");
    expect(facts.context).toBe("1M");
    expect(facts.input).toBe(entry.input.join(", "));
    expect(facts.price).toMatch(/^\$[\d.]+ · \$[\d.]+ \/ 1M$/);
    expect(priceLabel("openrouter/x", { price: [0.2741, 4.4] })).toBe("$0.27 · $4.40 / 1M");
    expect(priceLabel("openrouter/x", { price: [2, 10] })).toBe("$2 · $10 / 1M");
    expect(priceLabel("openrouter/x", { price: [0, 0] })).toBe("free");
  });

  it("reads a ChatGPT plan model from the OpenAI row but never prices it", () => {
    expect(values("chatgpt-plan/gpt-6.2-astra")).toEqual({
      provider: "ChatGPT plan", model: "gpt-6.2-astra", context: "922K", input: "text, image, PDF", price: "on your plan",
    });
    expect(priceLabel("openai/gpt-6.2-astra")).toBe("$8 · $40 / 1M");
  });

  it("shows only what it knows for a model outside the catalog", () => {
    expect(values("casa/llama3:8b", "ollama/casa")).toEqual({ provider: "ollama/casa", model: "llama3:8b" });
    expect(modelFactsLine("casa/llama3:8b")).toBe("");
  });

  it("packs the same facts into one line for the phone", () => {
    expect(modelFactsLine("anthropic/claude-sonnet-5-5")).toBe("1M · text, image, PDF · $2 · $10 / 1M");
    expect(modelFactsLine("chatgpt-plan/gpt-6.2-sol")).toBe("922K · text, image, PDF · plan");
  });
});

describe("ModelCard", () => {
  it("draws provider, model, context, input and price as labelled dense rows, values in medium weight", () => {
    render(<ModelCard model={{ id: "openai/gpt-6.2-astra", label: "gpt-6.2-astra" }} provider="OpenAI" />);
    const card = document.querySelector("[data-model-card]");
    expect([...card.querySelectorAll("[data-fact]")].map((n) => n.dataset.fact)).toEqual(["provider", "model", "context", "input", "price"]);
    expect(card.children).toHaveLength(5);
    for (const row of card.children) expect(row.className).toMatch(/detailDense/);
    expect(card.querySelector('[data-fact="model"]').className).toMatch(/mono/);
    expect(card.querySelector('[data-fact="price"]').textContent).toBe("$8 · $40 / 1M");
    const css = readFileSync(join(import.meta.dirname, "ModelCard.module.css"), "utf8");
    expect(css).toMatch(/\.value \{[^}]*font-weight: var\(--fw-medium\)/);
  });

  it("names a model outside the catalog with no fact rows at all", () => {
    render(<ModelCard model={{ id: "casa/llama3:8b", label: "llama3:8b" }} provider="ollama/casa" />);
    const card = document.querySelector("[data-model-card]");
    expect(card.textContent).toBe("Providerollama/casaModelllama3:8b");
  });
});

const MODELS = {
  "chatgpt-plan": [{ id: "chatgpt-plan/gpt-6.2-sol", label: "gpt-6.2-sol" }, { id: "chatgpt-plan/gpt-6.2-astra", label: "gpt-6.2-astra" }],
  openrouter: [{ id: "openrouter/deepseek/deepseek-v4-pro-0813", label: "deepseek-v4-pro-0813" }],
};

describe("composer picker card", () => {
  const open = () => {
    const renderCard = vi.fn((m, provider) => <span data-testid="card">{`${provider} ${m.id}`}</span>);
    render(<DsModelPicker currentModel="chatgpt-plan/gpt-6.2-sol" models={MODELS} renderCard={renderCard} />);
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    return renderCard;
  };

  const layout = (popLeft) => {
    const box = (el) => {
      if (el.getAttribute?.("role") === "option" && el.textContent.includes("deepseek")) return { top: 300, left: 0, width: 300, height: 40 };
      if (String(el.className).includes("modelPickerPop")) return { top: 0, left: popLeft, width: 340, height: 400 };
      if (String(el.className).includes("modelPickerWrap")) return { top: 0, left: 0, width: 500, height: 32 };
      return { top: 0, left: 0, width: 0, height: 0 };
    };
    const props = { offsetTop: "top", offsetLeft: "left", offsetWidth: "width", offsetHeight: "height" };
    for (const [prop, key] of Object.entries(props)) {
      vi.spyOn(HTMLElement.prototype, prop, "get").mockImplementation(function get() { return box(this)[key]; });
    }
  };

  it("opens the card for the hovered row after a beat, level with it, measured from layout so the menu's scale-in never skews it", () => {
    vi.useFakeTimers();
    try {
      open();
      layout(120);
      vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(() => ({ top: 999, left: 0, right: 0, width: 0, height: 0 }));
      fireEvent.mouseEnter(screen.getByRole("option", { name: /deepseek/ }));
      expect(screen.queryByTestId("card")).toBeNull();
      act(() => { vi.advanceTimersByTime(CARD_HOVER_MS); });
      const card = screen.getByTestId("card");
      expect(card.textContent).toBe("OpenRouter openrouter/deepseek/deepseek-v4-pro-0813");
      expect(card.parentElement.style.top).toBe("320px");
      expect(card.parentElement.dataset.side).toBe("right");
      expect(card.parentElement.style.left).toBe("calc(460px + var(--sp-8))");
      fireEvent.mouseLeave(screen.getByRole("listbox"));
      expect(screen.queryByTestId("card")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the card level with its row after the list has scrolled", () => {
    open();
    layout(120);
    const list = screen.getByRole("listbox").parentElement;
    Object.defineProperty(list, "scrollTop", { configurable: true, value: 250 });
    document.documentElement.dataset.modality = "keyboard";
    try {
      fireEvent.focus(screen.getByRole("option", { name: /deepseek/ }));
    } finally {
      delete document.documentElement.dataset.modality;
    }
    expect(screen.getByTestId("card").parentElement.style.top).toBe("70px");
  });

  it("never brings back a card whose hover beat outlived the menu", () => {
    vi.useFakeTimers();
    try {
      open();
      layout(120);
      fireEvent.mouseEnter(screen.getByRole("option", { name: /deepseek/ }));
      fireEvent.keyDown(document.activeElement, { key: "Escape" });
      act(() => { vi.advanceTimersByTime(CARD_HOVER_MS + 300); });
      fireEvent.click(screen.getByRole("button", { expanded: false }));
      expect(screen.queryByTestId("card")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps Manage usage out of arrow and Home navigation", () => {
    render(<DsModelPicker currentModel="chatgpt-plan/gpt-6.2-sol" models={MODELS} renderCard={() => null} />);
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    fireEvent.keyDown(document.activeElement, { key: "Home" });
    expect(document.activeElement.getAttribute("role")).toBe("option");
    fireEvent.keyDown(document.activeElement, { key: "ArrowUp" });
    expect(document.activeElement.textContent).not.toMatch(/Manage usage/);
  });

  it("sits left of the menu when there is room there, and glides between rows without waiting", () => {
    open();
    layout(400);
    const row = screen.getByRole("option", { name: /deepseek/ });
    document.documentElement.dataset.modality = "keyboard";
    try {
      fireEvent.focus(row);
    } finally {
      delete document.documentElement.dataset.modality;
    }
    const card = screen.getByTestId("card").parentElement;
    expect(card.dataset.side).toBe("left");
    expect(card.style.right).toBe("calc(100px + var(--sp-8))");
    fireEvent.mouseEnter(screen.getByRole("option", { name: /astra/ }));
    expect(screen.getByTestId("card").textContent).toMatch(/astra/);
  });

  it("does not pop a card from the focus the menu takes when it opens with the mouse", () => {
    open();
    expect(screen.queryByTestId("card")).toBeNull();
  });
});

describe("review regressions", () => {
  it("keeps the facts of a routing suffix's base model but drops its price", () => {
    const facts = Object.fromEntries(modelFacts("openrouter/deepseek/deepseek-v4.1-flash:nitro").map((r) => [r.key, r.value]));
    expect(facts.context).toBe("1M");
    expect(facts.input).toBe("text, image");
    expect(facts.price).toBeUndefined();
    expect(modelFactsLine("openrouter/deepseek/deepseek-v4.1-flash:weird")).toBe("");
  });

  it("opens on a model, never on Manage usage, even with a ChatGPT plan group first", () => {
    render(<DsModelPicker currentModel="chatgpt-plan/gpt-6.2-sol" models={MODELS} renderCard={() => null} />);
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    expect(document.activeElement.getAttribute("role")).toBe("option");
  });

  it("opens the card from the keyboard, links it to the row and drops it when focus leaves the list", () => {
    document.documentElement.dataset.modality = "keyboard";
    try {
      render(<DsModelPicker currentModel="openrouter/deepseek/deepseek-v4-pro-0813" models={{ openrouter: MODELS.openrouter }} renderCard={(m) => <span data-testid="card">{m.id}</span>} />);
      fireEvent.click(screen.getByRole("button", { expanded: false }));
      const row = screen.getByRole("option");
      fireEvent.focus(row);
      const card = screen.getByTestId("card");
      expect(row.getAttribute("aria-describedby")).toBe(card.parentElement.id);
      fireEvent.blur(screen.getByRole("listbox"), { relatedTarget: document.body });
      expect(screen.queryByTestId("card")).toBeNull();
    } finally {
      delete document.documentElement.dataset.modality;
    }
  });

  it("keeps the card shut on the focus a pointer-opened menu takes", () => {
    document.documentElement.dataset.modality = "pointer";
    try {
      render(<DsModelPicker currentModel="openrouter/deepseek/deepseek-v4-pro-0813" models={{ openrouter: MODELS.openrouter }} renderCard={(m) => <span data-testid="card">{m.id}</span>} />);
      fireEvent.click(screen.getByRole("button", { expanded: false }));
      fireEvent.focus(screen.getByRole("option"));
      expect(screen.queryByTestId("card")).toBeNull();
    } finally {
      delete document.documentElement.dataset.modality;
    }
  });
});

describe("composer trigger", () => {
  it("names the model with no leading glyph, only the chevron, and tints an override with the accent", () => {
    render(<DsModelPicker currentModel="openrouter/deepseek/deepseek-v4-pro-0813" models={{ openrouter: MODELS.openrouter }} mode="override" accent="#3899e2" />);
    const trigger = screen.getByRole("button", { expanded: false });
    expect(trigger.querySelectorAll("svg")).toHaveLength(1);
    expect(trigger.textContent).toBe("deepseek-v4-pro-0813");
  });
});

describe("second review", () => {
  it("names the model in the card exactly as its row does, so two rows that differ keep differing", () => {
    render(<ModelCard model={{ id: "openrouter/acme/twin", label: "acme/twin" }} provider="OpenRouter" />);
    expect(document.querySelector('[data-fact="model"]').textContent).toBe("acme/twin");
  });

  it("covers the curated Gemini and Groq models too", () => {
    expect(modelFactsLine("gemini/gemini-4-carbon")).not.toBe("");
    expect(modelFactsLine("groq/openai/gpt-oss-120b")).not.toBe("");
  });

  it("drops the card when the list scrolls under it", () => {
    render(<DsModelPicker currentModel="openrouter/deepseek/deepseek-v4-pro-0813" models={{ openrouter: MODELS.openrouter }} renderCard={(m) => <span data-testid="card">{m.id}</span>} />);
    fireEvent.click(screen.getByRole("button", { expanded: false }));
    document.documentElement.dataset.modality = "keyboard";
    try {
      fireEvent.focus(screen.getByRole("option"));
    } finally {
      delete document.documentElement.dataset.modality;
    }
    expect(screen.getByTestId("card")).toBeTruthy();
    fireEvent.scroll(screen.getByRole("listbox").parentElement);
    expect(screen.queryByTestId("card")).toBeNull();
  });
});
