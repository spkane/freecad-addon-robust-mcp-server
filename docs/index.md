---
hide:
  - toc
---

# Build in FreeCAD with your AI assistant

<div class="landing" markdown>

<div class="landing-hero" markdown>
<div class="landing-hero__copy" markdown>

<span class="landing-eyebrow">FREECAD + MODEL CONTEXT PROTOCOL</span>

## Connect your assistant and make your first part

Start here to install the workbench and server, choose a modeling workflow,
or find a reference. Your MCP client talks to a local server. A paired
bridge inside FreeCAD makes changes to the document.

[Quick start](getting-started/installation.md){ .md-button .md-button--primary }
[Explore the tools](guide/tools.md){ .md-button }

<span class="landing-note">Open source · 176 default tools · GUI and headless modes</span>

</div>
<div class="landing-hero__visual" markdown>

![An example mounting bracket rendered in the FreeCAD 3D view](assets/images/bracket-example.webp)

<span class="landing-image-caption">EXAMPLE MODEL · FREECAD 3D VIEW</span>

</div>
</div>

<div class="landing-section-heading" markdown>

<span class="landing-eyebrow">A PRACTICAL CAD COMPANION</span>

## Work in the tools you already use

Choose a task below or browse the [tool reference](guide/tools.md)
and [resources and prompts](guide/resources.md).

</div>

<div class="landing-grid" markdown>

<div class="landing-card" markdown>

### Create and edit

Build primitives and PartDesign features, combine geometry, and work with
documents and objects through natural-language requests.

</div>
<div class="landing-card" markdown>

### Inspect and iterate

Ask about objects and properties, adjust a model, and capture views in FreeCAD's
GUI to review the result as you work.

</div>
<div class="landing-card" markdown>

### Make and share

[Inspect toolpaths and simulate cuts](guide/tools.md#checking-cam-paths-and-simulated-cuts)
before machining. Review helical cuts, drilling depths and possible gouges.
Export models as STEP or STL.

</div>
</div>

<div class="landing-feature" markdown>
<div class="landing-feature__visual" markdown>

![An example bearing mount rendered in FreeCAD](assets/images/bearing-mount-example.webp)

<span class="landing-image-caption">EXAMPLE MODEL · FREECAD 3D VIEW</span>

</div>
<div class="landing-feature__copy" markdown>

<span class="landing-eyebrow">IDEAS TO TRY</span>

## Start with a useful request

- “Create a mounting bracket with four bolt holes.”
- “Inspect this part and tell me its dimensions and volume.”
- “Export the current model to STEP and STL.”
- “Show an isometric view and capture a screenshot.”

Before manufacturing a part, review the generated geometry and dimensions.

[Try a complete workflow](guide/workflows.md) · [View all tools](guide/tools.md)

</div>
</div>

<div class="landing-section-heading" markdown>

<span class="landing-eyebrow">GET CONNECTED</span>

## Connect your MCP client

</div>
<div class="landing-steps" markdown>

<div markdown>

### 01 · Install

Install **Robust MCP Bridge** from FreeCAD’s **Tools > Addon Manager**, then
install the MCP server with pip. The [quick start](getting-started/installation.md)
walks through both components and their updates.

</div>
<div markdown>

### 02 · Pair and start

Pair under your FreeCAD user account and [start the bridge](guide/workbench.md).

</div>
<div markdown>

### 03 · Connect your assistant

Use the [client settings](getting-started/configuration.md#mcp-client-configuration)
for Codex, Claude, Cursor or another MCP-compatible client.

</div>
</div>

<div class="landing-status" markdown>
<div markdown>

### See when the bridge is running

The workbench toolbar starts and stops the bridge. Its status indicator shows
when the local connection is available. Pairing limits bridge access to paired
clients, and supported GUI/socket workflows can request local review for
sensitive operations. Review the security guide for the limits of these controls.

[Workbench guide](guide/workbench.md) · [Security guide](guide/security.md)

</div>
<div class="landing-status__images" markdown>

![FreeCAD Robust MCP Bridge toolbar](assets/images/bridge-toolbar.png)

![FreeCAD with the standalone bridge permissions warning in the status bar](assets/images/bridge-permissions-full.png)

</div>
</div>

<div class="landing-bottom" markdown>

## Ready to connect?

Follow the quick start to set up FreeCAD, the bridge, and your MCP client.

[Get started](getting-started/installation.md){ .md-button .md-button--primary }
[View on GitHub](https://github.com/spkane/freecad-addon-robust-mcp-server){ .md-button }

</div>
</div>
