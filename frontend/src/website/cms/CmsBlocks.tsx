import type { Block, CmsPage } from "./types";

/**
 * The page's blocks in order (Q-03-T08 frame). Each block renders as its own section; the
 * block components themselves arrive with the renderer (Q-03-T13).
 */
export function CmsBlocks({ page }: { page: CmsPage }) {
  return (
    <>
      {page.blocks.map((block: Block) => (
        <section key={block.id} id={block.id} data-block-type={block.type}>
          {"heading" in block.data && block.data.heading ? <h2>{block.data.heading}</h2> : null}
        </section>
      ))}
    </>
  );
}
