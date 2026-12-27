"use client";
// A slot's picture on the product page. While it works: the halftone wave, over the bare room once one is picked.
// When a render arrives, it is hung over what was there in drops, like wallpaper (app/globals.css).
import { type CSSProperties, type ReactNode, useEffect, useState } from "react";
import { fileUrl, previewUrl, type RenderView, type Tagged } from "@/lib/types";

const DROPS = 4;

// What the preview shows, the slot's frame of the room photo, as width over height.
export function frameAspect(r: RenderView): number {
  if (!r.plate_size) return 4 / 3;
  return (r.frame[2] * r.plate_size[0]) / (r.frame[3] * r.plate_size[1]);
}

// Keeps the old picture under a new one until the new one has loaded and been hung.
function useHang(src: string | null) {
  const [shown, setShown] = useState(src);
  const [under, setUnder] = useState<string | null>(null);
  const [hanging, setHanging] = useState(false);
  useEffect(() => {
    if (!src || src === shown) return;
    const img = new Image();
    img.onload = () => {
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      setUnder(still ? null : shown);
      setShown(src);
      setHanging(!still);
    };
    img.src = src;
    return () => {
      img.onload = null;
    };
  }, [src, shown]);
  const hung = () => {
    setHanging(false);
    setUnder(null);
  };
  return { shown, under, hanging, hung };
}

export function SlotMedia({
  product,
  r,
  index,
  working,
  dim = false,
  onOpen,
  children,
}: {
  product: Tagged;
  r: RenderView | null; // null while the rooms are being picked
  index: number;
  working: boolean;
  dim?: boolean;
  onOpen?: () => void;
  children?: ReactNode; // chips and notes over the picture
}) {
  const { shown, under, hanging, hung } = useHang(r?.preview ? previewUrl(product, r.preview) : null);
  const [fx, fy, fw, fh] = r?.frame ?? [0, 0, 1, 1];
  const ar = r ? frameAspect(r) : 4 / 3;
  const plate = r?.mockup_id
    ? fileUrl({ id: r.mockup_id, tag: product.tag, prepared_at: r.room_prepared_at }, "preview_plate.jpg")
    : null;

  return (
    // no background of its own: a photo narrower or wider than 4:3 sits on the card, which keeps its outline
    <div className="relative aspect-[4/3] overflow-hidden [container-type:size]">
      {/* the frame's own shape, as large as fits: the room photo and the render line up inside it */}
      <div
        className={`absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 overflow-hidden transition-[opacity,filter] ${dim ? "opacity-40 grayscale" : ""}`}
        style={{ width: `min(100cqw, ${ar} * 100cqh)`, aspectRatio: String(ar) }}
      >
        {plate && (!shown || (hanging && !under)) && (
          // eslint-disable-next-line @next/next/no-img-element -- the bare room through our proxy
          <img
            src={plate}
            alt=""
            className="absolute max-w-none opacity-60 saturate-50"
            style={{ width: `${100 / fw}%`, height: `${100 / fh}%`, left: `${(-fx / fw) * 100}%`, top: `${(-fy / fh) * 100}%` }}
          />
        )}
        {hanging && under && (
          // eslint-disable-next-line @next/next/no-img-element -- the previous render, under the new one
          <img src={under} alt="" className="absolute inset-0 size-full object-cover" />
        )}
        {shown &&
          (hanging ? (
            Array.from({ length: DROPS }, (_, i) => (
              // eslint-disable-next-line @next/next/no-img-element -- one drop of the new render
              <img
                key={i}
                src={shown}
                alt=""
                className="hang-drop absolute inset-0 size-full object-cover"
                style={
                  {
                    "--l": `${(i * 100) / DROPS}%`,
                    "--r": `${((DROPS - 1 - i) * 100) / DROPS}%`,
                    animationDelay: `${i * 130}ms`,
                  } as CSSProperties
                }
                onAnimationEnd={i === DROPS - 1 ? hung : undefined}
              />
            ))
          ) : (
            // eslint-disable-next-line @next/next/no-img-element -- served by our own proxy, already sized
            <img src={shown} alt="" className="absolute inset-0 size-full object-cover" />
          ))}
      </div>
      {working && <div className="halftone" style={{ "--ht-delay": `${-index * 1.7}s` } as CSSProperties} />}
      {onOpen && (
        // for the mouse and touch, so no focus ring: closing the viewer handed focus back here and the browser's ring
        // showed, clipped by the card. Out of the Tab order too; the keyboard opens the viewer by the frames button.
        <button
          type="button"
          aria-label="View"
          tabIndex={-1}
          className="absolute inset-0 cursor-[var(--cursor-interactive)] outline-none"
          onClick={onOpen}
        />
      )}
      {children}
    </div>
  );
}
