import { expect, test, type Page } from "@playwright/test";

// Each run gets a fresh ledger from the real pipeline on the seeded corpus
// (see playwright.config.ts), so the documents and flags below are fixed.

const SHOTS = process.env.SHOTS; // folder for README screenshots, when set

async function shot(page: Page, name: string) {
  if (!SHOTS) return;
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${SHOTS}/${name}` });
}

test("W2-2: click a field and its source clause lights up", async ({
  page,
}) => {
  await page.goto("/?doc=doc-03");
  await page
    .getByTestId("field-payment_terms_days")
    .getByRole("button")
    .first()
    .click();
  const clause = page.getByTestId("clause-4.2");
  await expect(clause).toHaveAttribute("data-lit", "true");
  await expect(clause).toContainText("within sixty days of receipt");
  await expect(page.getByTestId("value-payment_terms_days")).toHaveText("60");

  await page.getByTestId("field-supplier").getByRole("button").first().click();
  await expect(page.getByTestId("clause-4.2")).not.toHaveAttribute(
    "data-lit",
    "true",
  );
  await expect(page.locator('[data-lit="true"]')).toContainText(
    "Ostrander Cold Chain Inc.",
  );
});

test("W2-3 / DOC-07: flags panel shows the re-read with before and after values", async ({
  page,
}) => {
  await page.goto("/?doc=doc-06");
  const flags = page.getByTestId("flags");
  await expect(flags).toContainText("amendment touches 4.2");
  const ba = page.getByTestId("before-after-payment_terms_days");
  await expect(ba).toContainText("fast pass 60");
  await expect(ba).toContainText("re-read 90");
  await page.getByTestId("flag-payment_terms_days").click();
  await expect(page.getByTestId("field-payment_terms_days")).toContainText(
    "Re-read by commercial-terms (careful) on 4.2",
  );
  await shot(page, "review-reread.png");
});

test("W2-4: a correction is appended to the ledger and the original is kept", async ({
  page,
}) => {
  await page.goto("/?doc=doc-09");
  await expect(page.getByTestId("doc-doc-09")).toContainText("1 to review");
  const row = page.getByTestId("field-liability_cap_usd");
  await expect(row).toContainText("needs review");
  await expect(page.getByTestId("value-liability_cap_usd")).toHaveText("none");

  await page.getByTestId("correct-liability_cap_usd").click();
  // A figure the contract never states is refused, like any reader's answer.
  await page.getByTestId("input-liability_cap_usd").fill("$1,000,000");
  await page.getByTestId("save-liability_cap_usd").click();
  await expect(row).toContainText("not stated in the contract");
  await page.getByTestId("input-liability_cap_usd").fill("$750,000");
  await page
    .getByLabel("Note", { exact: true })
    .fill("clause 5.1: greater of $750,000 and annual fees");
  await page.getByTestId("save-liability_cap_usd").click();

  await expect(page.getByTestId("value-liability_cap_usd")).toHaveText(
    "750,000",
  );
  await expect(row).toContainText("corrected");
  await expect(row).toContainText("Extracted value none is kept in the ledger");
  await expect(page.getByTestId("history-liability_cap_usd")).toContainText(
    "correct none → 750,000",
  );
  await expect(page.getByTestId("doc-doc-09")).not.toContainText("to review");
  await shot(page, "review-correction.png");

  // The API shows the same thing: extraction unchanged, review appended.
  const view = await (await page.request.get("/api/jobs/1/docs/doc-09")).json();
  const cap = view.fields.find(
    (f: { field: string }) => f.field === "liability_cap_usd",
  );
  expect(cap.value).toBeNull();
  expect(cap.effective.value).toBe(750000);
  expect(cap.reviews).toHaveLength(1);
});

test("accepting a field records a review without changing its value", async ({
  page,
}) => {
  await page.goto("/?doc=doc-01");
  await page
    .getByTestId("field-governing_law")
    .getByRole("button")
    .first()
    .click();
  const before = await page.getByTestId("value-governing_law").innerText();
  await page.getByTestId("accept-governing_law").click();
  await expect(page.getByTestId("field-governing_law")).toContainText(
    "confirmed",
  );
  await expect(page.getByTestId("value-governing_law")).toHaveText(before);
});

test("gold labels can be compared for the eval corpus", async ({ page }) => {
  await page.goto("/?doc=doc-03");
  await page.getByTestId("show-labels").check();
  await expect(page.getByTestId("label-payment_terms_days")).toHaveText(
    "matches label",
  );
});

test("W2-5: job tree shows every document, its subtasks and cost", async ({
  page,
}) => {
  await page.goto("/?tab=tree");
  const tree = page.getByTestId("job-tree");
  await expect(tree.locator('[data-testid^="tree-doc-"]')).toHaveCount(25);
  await expect(page.getByTestId("stat-Documents")).toHaveText("25");
  await expect(page.getByTestId("tree-doc-08")).toContainText("reread");
  await expect(page.getByTestId("tree-doc-08")).toContainText(
    "amendment touches 2.2",
  );
  // The correction test may already have reviewed doc-09 on this server.
  await expect(page.getByTestId("tree-doc-09")).toContainText(
    /(waiting on review|reviewed): liability_cap_usd/,
  );
  await shot(page, "review-job-tree.png");
  await page
    .getByTestId("tree-doc-08")
    .getByRole("button", { name: "open" })
    .click();
  await expect(page.getByTestId("flags")).toContainText(
    "amendment touches 2.2",
  );
});
