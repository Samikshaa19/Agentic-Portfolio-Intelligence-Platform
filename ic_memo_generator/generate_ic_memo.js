/**
 * IC Memo Word Document Generator
 * Bonus Task — DOCX export of ICMeetingPackage data
 *
 * Usage:
 *   node generate_ic_memo.js <input_json> <output_docx>
 *
 * input_json: path to a JSON file with ICMeetingPackage fields
 * output_docx: path to write the .docx file
 *
 * Or called programmatically from Python via:
 *   subprocess.run(["node", "generate_ic_memo.js", json_path, output_path])
 */

const fs = require("fs");
const path = require("path");

const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, AlignmentType, HeadingLevel, BorderStyle, WidthType,
  ShadingType, VerticalAlign, PageNumber, LevelFormat, PageBreak,
} = require("docx");

// ── Colour palette ────────────────────────────────────────────────────────────
const COLORS = {
  primary:    "1E3A5F",   // dark navy
  accent:     "2E75B6",   // PE blue
  green:      "1D9E75",   // good score
  amber:      "BA7517",   // moderate score
  red:        "C0392B",   // weak score
  lightGray:  "F2F2F2",   // table header bg
  midGray:    "D9D9D9",   // divider
  white:      "FFFFFF",
  textDark:   "1A1A1A",
  textMuted:  "555555",
};

const LEVEL_COLORS = {
  1: "E24B4A",   // Nascent   — red
  2: "EF9F27",   // Developing— amber
  3: "EAB308",   // Adequate  — yellow
  4: "22C55E",   // Good      — green
  5: "14B8A6",   // Excellent — teal
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function border(color = "CCCCCC") {
  return { style: BorderStyle.SINGLE, size: 1, color };
}

function cellBorders(color = "CCCCCC") {
  const b = border(color);
  return { top: b, bottom: b, left: b, right: b };
}

function heading1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 300, after: 120 },
    children: [new TextRun({ text, bold: true, size: 32, font: "Arial", color: COLORS.primary })],
  });
}

function heading2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 240, after: 80 },
    children: [new TextRun({ text, bold: true, size: 26, font: "Arial", color: COLORS.accent })],
    border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: COLORS.accent, space: 1 } },
  });
}

function body(text, opts = {}) {
  return new Paragraph({
    spacing: { before: 60, after: 60 },
    children: [new TextRun({
      text,
      size: 22,
      font: "Arial",
      color: COLORS.textDark,
      ...opts,
    })],
  });
}

function bulletItem(text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { before: 40, after: 40 },
    children: [new TextRun({ text, size: 22, font: "Arial", color: COLORS.textDark })],
  });
}

function spacer() {
  return new Paragraph({ spacing: { before: 60, after: 60 }, children: [new TextRun("")] });
}

function recColor(rec) {
  if (rec === "BUY" || rec === "PROCEED")        return COLORS.green;
  if (rec === "HOLD" || rec === "PROCEED WITH CAUTION") return COLORS.amber;
  return COLORS.red;
}

function scoreColor(score) {
  if (score >= 60) return COLORS.green;
  if (score >= 40) return COLORS.amber;
  return COLORS.red;
}

// ── Cover / title block ───────────────────────────────────────────────────────

function buildCover(data) {
  const rec = (data.recommendation || "HOLD").toUpperCase();
  const ticker = data.company?.ticker || data.ticker || "N/A";
  const name   = data.company?.name   || data.company_name || ticker;
  const date   = new Date(data.generated_at || new Date()).toLocaleDateString("en-US", {
    year: "numeric", month: "long", day: "numeric"
  });

  return [
    spacer(),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 480, after: 120 },
      children: [new TextRun({
        text: "INVESTMENT COMMITTEE MEMORANDUM",
        bold: true, size: 36, font: "Arial", color: COLORS.primary,
      })],
    }),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 60, after: 60 },
      children: [new TextRun({
        text: `${name}  (${ticker})`,
        bold: true, size: 48, font: "Arial", color: COLORS.primary,
      })],
    }),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 60, after: 240 },
      children: [new TextRun({ text: `PE Org-AI-R Assessment  |  ${date}`, size: 22, font: "Arial", color: COLORS.textMuted })],
    }),
    // Recommendation badge
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 120, after: 120 },
      shading: { fill: recColor(rec), type: ShadingType.CLEAR },
      children: [new TextRun({
        text: `  RECOMMENDATION: ${rec}  `,
        bold: true, size: 36, font: "Arial", color: COLORS.white,
      })],
    }),
    spacer(),
    new Paragraph({ children: [new PageBreak()] }),
  ];
}

// ── Scores summary table ──────────────────────────────────────────────────────

function buildSummaryTable(data) {
  const assessment = data.assessment || {};
  const orgAir  = assessment.org_air_score ?? data.org_air ?? "N/A";
  const vr      = assessment.vr_score      ?? data.vr_score ?? "N/A";
  const hr      = assessment.hr_score      ?? data.hr_score ?? "N/A";
  const synergy = assessment.synergy_score ?? data.synergy_score ?? "N/A";
  const ci      = assessment.confidence_interval || [null, null];
  const ciStr   = ci[0] != null ? `[${Number(ci[0]).toFixed(1)}, ${Number(ci[1]).toFixed(1)}]` : "N/A";

  const headerShading = { fill: COLORS.primary, type: ShadingType.CLEAR };
  const headerRun = (t) => new TextRun({ text: t, bold: true, size: 20, font: "Arial", color: COLORS.white });
  const cellRun   = (t) => new TextRun({ text: String(t), size: 20, font: "Arial", color: COLORS.textDark });
  const valRun    = (t, color) => new TextRun({ text: String(t), bold: true, size: 22, font: "Arial", color });

  const COL = [2340, 2340, 2340, 2340];  // 4 cols × 2340 = 9360 DXA

  function headerCell(text) {
    return new TableCell({
      borders: cellBorders(COLORS.accent),
      shading: headerShading,
      width: { size: COL[0], type: WidthType.DXA },
      margins: { top: 80, bottom: 80, left: 120, right: 120 },
      children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [headerRun(text)] })],
    });
  }

  function dataCell(text, color) {
    return new TableCell({
      borders: cellBorders(),
      width: { size: COL[0], type: WidthType.DXA },
      margins: { top: 80, bottom: 80, left: 120, right: 120 },
      verticalAlign: VerticalAlign.CENTER,
      children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [color ? valRun(text, color) : cellRun(text)],
      })],
    });
  }

  return [
    heading2("Scores at a Glance"),
    new Table({
      width: { size: 9360, type: WidthType.DXA },
      columnWidths: COL,
      rows: [
        new TableRow({ children: [
          headerCell("Org-AI-R"), headerCell("V^R"), headerCell("H^R"), headerCell("Confidence Interval"),
        ]}),
        new TableRow({ children: [
          dataCell(typeof orgAir === "number" ? orgAir.toFixed(1) : orgAir, scoreColor(orgAir)),
          dataCell(typeof vr === "number" ? vr.toFixed(1) : vr, COLORS.accent),
          dataCell(typeof hr === "number" ? hr.toFixed(1) : hr, COLORS.textMuted),
          dataCell(ciStr),
        ]}),
      ],
    }),
    spacer(),
  ];
}

// ── Executive summary ─────────────────────────────────────────────────────────

function buildExecutiveSummary(data) {
  const summary = data.executive_summary || data.summary || "No summary available.";
  const rec = data.recommendation || "N/A";
  return [
    heading2("Executive Summary"),
    new Paragraph({
      spacing: { before: 60, after: 60 },
      shading: { fill: COLORS.lightGray, type: ShadingType.CLEAR },
      children: [new TextRun({ text: summary, size: 22, font: "Arial", color: COLORS.textDark, italics: true })],
    }),
    spacer(),
    new Paragraph({
      spacing: { before: 60, after: 120 },
      children: [
        new TextRun({ text: "Recommendation: ", bold: true, size: 24, font: "Arial", color: COLORS.textDark }),
        new TextRun({ text: rec, bold: true, size: 24, font: "Arial", color: recColor(rec.toUpperCase()) }),
      ],
    }),
    spacer(),
  ];
}

// ── Dimension scores table ────────────────────────────────────────────────────

function buildDimensionTable(data) {
  const justifications = data.dimension_justifications || {};
  const assessment     = data.assessment || {};
  const dimScores      = assessment.dimension_scores || {};

  const DIMS = [
    "data_infrastructure", "ai_governance", "technology_stack",
    "talent", "leadership", "use_case_portfolio", "culture",
  ];

  const COL = [3200, 1200, 1200, 1560, 2200]; // sum = 9360

  function headerCell(text, w) {
    return new TableCell({
      borders: cellBorders(COLORS.accent),
      shading: { fill: COLORS.primary, type: ShadingType.CLEAR },
      width: { size: w, type: WidthType.DXA },
      margins: { top: 80, bottom: 80, left: 120, right: 120 },
      children: [new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [new TextRun({ text, bold: true, size: 18, font: "Arial", color: COLORS.white })],
      })],
    });
  }

  const rows = [
    new TableRow({ tableHeader: true, children: [
      headerCell("Dimension",  COL[0]),
      headerCell("Score",      COL[1]),
      headerCell("Level",      COL[2]),
      headerCell("Evidence",   COL[3]),
      headerCell("Summary",    COL[4]),
    ]}),
  ];

  DIMS.forEach((dim, i) => {
    const just  = justifications[dim] || {};
    const score = just.score ?? dimScores[dim] ?? "N/A";
    const level = just.level ?? "N/A";
    const levelName = just.level_name ?? "";
    const strength  = just.evidence_strength || "N/A";
    const summary   = (just.summary || "").slice(0, 120);
    const fill = i % 2 === 0 ? COLORS.white : "F8F8F8";
    const levelColor = LEVEL_COLORS[level] || COLORS.textMuted;

    function dc(text, w, color, center = false) {
      return new TableCell({
        borders: cellBorders(),
        shading: { fill, type: ShadingType.CLEAR },
        width: { size: w, type: WidthType.DXA },
        margins: { top: 60, bottom: 60, left: 100, right: 100 },
        children: [new Paragraph({
          alignment: center ? AlignmentType.CENTER : AlignmentType.LEFT,
          children: [new TextRun({ text: String(text), size: 18, font: "Arial", color: color || COLORS.textDark })],
        })],
      });
    }

    rows.push(new TableRow({ children: [
      dc(dim.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase()), COL[0]),
      dc(typeof score === "number" ? score.toFixed(1) : score, COL[1], scoreColor(score), true),
      dc(level !== "N/A" ? `L${level} ${levelName}` : "N/A", COL[2], levelColor, true),
      dc(strength.charAt(0).toUpperCase() + strength.slice(1), COL[3], COLORS.textMuted, true),
      dc(summary, COL[4]),
    ]}));
  });

  return [
    heading2("Seven-Dimension Scorecard"),
    new Table({
      width: { size: 9360, type: WidthType.DXA },
      columnWidths: COL,
      rows,
    }),
    spacer(),
  ];
}

// ── Strengths & Risks ─────────────────────────────────────────────────────────

function buildStrengthsRisks(data) {
  const strengths = data.key_strengths || [];
  const risks     = data.key_risks     || [];

  const items = [];

  items.push(heading2("Key Strengths"));
  if (strengths.length === 0) {
    items.push(body("No key strengths identified.", { color: COLORS.textMuted, italics: true }));
  } else {
    strengths.forEach(s => items.push(bulletItem(s)));
  }
  items.push(spacer());

  items.push(heading2("Key Risks"));
  if (risks.length === 0) {
    items.push(body("No key risks identified.", { color: COLORS.textMuted, italics: true }));
  } else {
    risks.forEach(r => items.push(bulletItem(r)));
  }
  items.push(spacer());

  return items;
}

// ── Value creation plan ───────────────────────────────────────────────────────

function buildValueCreation(data) {
  const plan = data.value_creation_plan?.gap_analysis || data.gap_analysis || {};
  const initiatives = plan.initiatives || [];
  const quickWins   = plan.quick_wins  || [];

  if (initiatives.length === 0 && quickWins.length === 0) return [];

  const items = [heading2("Value Creation Plan")];

  if (initiatives.length > 0) {
    items.push(body("Priority Initiatives (100-day plan):", { bold: true }));
    initiatives.forEach(init => {
      const text = `${(init.dimension || "").replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase())}: ` +
                   `${init.initiative || ""} — ${init.expected_uplift || ""} in ${init.timeline_days || 90} days`;
      items.push(bulletItem(text));
    });
    items.push(spacer());
  }

  if (quickWins.length > 0) {
    items.push(body("Quick Wins (30 days):", { bold: true }));
    quickWins.forEach(w => items.push(bulletItem(w)));
    items.push(spacer());
  }

  const ebitda = plan.projected_ebitda;
  if (ebitda?.scenarios) {
    const s = ebitda.scenarios;
    items.push(body("Projected EBITDA Impact:", { bold: true }));
    items.push(bulletItem(`Conservative: ${s.conservative}`));
    items.push(bulletItem(`Base case:    ${s.base}`));
    items.push(bulletItem(`Optimistic:   ${s.optimistic}`));
    if (ebitda.requires_approval) {
      items.push(new Paragraph({
        spacing: { before: 60, after: 60 },
        shading: { fill: "FEF3C7", type: ShadingType.CLEAR },
        children: [new TextRun({
          text: "⚠  HITL approval required — projected EBITDA impact exceeds 5%",
          bold: true, size: 20, font: "Arial", color: COLORS.amber,
        })],
      }));
    }
    items.push(spacer());
  }

  return items;
}

// ── SEC analysis ──────────────────────────────────────────────────────────────

function buildSecAnalysis(data) {
  const sec = data.sec_analysis || {};
  if (!sec.ai_mentions_count && !sec.risk_flags?.length) return [];

  const items = [heading2("SEC Filing Analysis")];
  items.push(body(`AI mentions in filings: ${sec.ai_mentions_count ?? "N/A"}`));
  items.push(body(`Dimensions covered: ${(sec.dimensions_covered || []).join(", ") || "N/A"}`));

  if (sec.risk_flags?.length > 0) {
    items.push(spacer());
    items.push(body("Risk flags from SEC filings:", { bold: true }));
    sec.risk_flags.forEach(f => items.push(bulletItem(f)));
  }
  items.push(spacer());
  return items;
}

// ── Footer ────────────────────────────────────────────────────────────────────

function buildFooter(ticker) {
  return new Footer({
    children: [
      new Paragraph({
        alignment: AlignmentType.CENTER,
        children: [
          new TextRun({ text: `PE Org-AI-R  |  ${ticker}  |  Confidential  |  Page `, size: 16, font: "Arial", color: COLORS.textMuted }),
          new TextRun({ children: [PageNumber.CURRENT], size: 16, font: "Arial", color: COLORS.textMuted }),
          new TextRun({ text: " of ", size: 16, font: "Arial", color: COLORS.textMuted }),
          new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, font: "Arial", color: COLORS.textMuted }),
        ],
      }),
    ],
  });
}

// ── Main builder ──────────────────────────────────────────────────────────────

function buildDocument(data) {
  const ticker = data.company?.ticker || data.ticker || "UNKNOWN";

  const children = [
    ...buildCover(data),
    ...buildExecutiveSummary(data),
    ...buildSummaryTable(data),
    ...buildDimensionTable(data),
    ...buildStrengthsRisks(data),
    ...buildValueCreation(data),
    ...buildSecAnalysis(data),
    spacer(),
    body(`Generated by PE Org-AI-R  |  ${new Date(data.generated_at || new Date()).toISOString()}`, {
      color: COLORS.textMuted, italics: true,
    }),
  ];

  return new Document({
    numbering: {
      config: [
        {
          reference: "bullets",
          levels: [{
            level: 0,
            format: LevelFormat.BULLET,
            text: "\u2022",
            alignment: AlignmentType.LEFT,
            style: { paragraph: { indent: { left: 720, hanging: 360 } } },
          }],
        },
      ],
    },
    styles: {
      default: {
        document: { run: { font: "Arial", size: 22, color: COLORS.textDark } },
      },
      paragraphStyles: [
        {
          id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { size: 32, bold: true, font: "Arial", color: COLORS.primary },
          paragraph: { spacing: { before: 300, after: 120 }, outlineLevel: 0 },
        },
        {
          id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { size: 26, bold: true, font: "Arial", color: COLORS.accent },
          paragraph: { spacing: { before: 240, after: 80 }, outlineLevel: 1 },
        },
      ],
    },
    sections: [{
      properties: {
        page: {
          size: { width: 12240, height: 15840 },
          margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
        },
      },
      footers: { default: buildFooter(ticker) },
      children,
    }],
  });
}

// ── Entry point ───────────────────────────────────────────────────────────────

async function main() {
  const [,, inputJson, outputDocx] = process.argv;

  if (!inputJson || !outputDocx) {
    console.error("Usage: node generate_ic_memo.js <input.json> <output.docx>");
    process.exit(1);
  }

  const raw  = fs.readFileSync(inputJson, "utf8");
  const data = JSON.parse(raw);
  const doc  = buildDocument(data);
  const buf  = await Packer.toBuffer(doc);
  fs.writeFileSync(outputDocx, buf);
  console.log(`IC Memo written to: ${outputDocx}`);
}

main().catch(err => { console.error(err); process.exit(1); });