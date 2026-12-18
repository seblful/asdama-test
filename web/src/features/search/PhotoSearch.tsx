import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { ReviewPhoto } from "../../api/client";
import { checkQuery, reviewPhotosQuery } from "../testset/queries";
import { ReviewPhotoPicker } from "../testset/ReviewPhotoPicker";
import { AnswerPanel } from "./AnswerPanel";
import { ExamplePhotos } from "./ExamplePhotos";
import { toyMarks } from "./marks";
import { PhotoDrop } from "./PhotoDrop";
import { QueryPhoto } from "./QueryPhoto";
import { searchUpload } from "./queries";
import { TruthCheck } from "./TruthCheck";
import { usePastedImage } from "./usePastedImage";

interface Upload {
  file: File;
  url: string;
}

/**
 * Search for a toy by photo: one the user brings, or a buyer's photo from the
 * held-out reviews, whose answer is then checked against the card the buyer got.
 * Before either, a few of those photos stand ready as examples of each answer.
 *
 * The chosen review photo lives in the URL, so an answer can be linked to.
 */
export function PhotoSearch({
  photoId,
  onPhotoChange,
}: {
  photoId?: string;
  onPhotoChange: (photoId: string | undefined) => void;
}) {
  const [upload, setUpload] = useState<Upload | null>(null);
  const uploadSearch = useMutation({ mutationFn: searchUpload });
  const photos = useQuery(reviewPhotosQuery);
  const check = useQuery({
    ...checkQuery(photoId ?? ""),
    enabled: photoId !== undefined,
  });
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => {
    return () => {
      if (upload) {
        URL.revokeObjectURL(upload.url);
      }
    };
  }, [upload]);

  function searchFile(file: File) {
    setUpload({ file, url: URL.createObjectURL(file) });
    onPhotoChange(undefined);
    uploadSearch.mutate(file);
  }
  usePastedImage(searchFile);

  function searchReview(photo: ReviewPhoto) {
    setUpload(null);
    uploadSearch.reset();
    onPhotoChange(photo.id);
    top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const reviewing = photoId !== undefined;
  const review = reviewing
    ? (check.data?.photo ?? photos.data?.find((photo) => photo.id === photoId))
    : undefined;
  let subject: { src: string; alt: string; caption: string } | undefined;
  if (review) {
    subject = {
      src: review.image_url,
      alt: "Фото покупателя из отзыва",
      caption: "Фото покупателя из отзыва на Wildberries",
    };
  } else if (!reviewing && upload) {
    subject = { src: upload.url, alt: "Ваше фото", caption: upload.file.name };
  }
  const answer = reviewing ? check.data?.answer : uploadSearch.data;
  const pending = reviewing ? check.isFetching : uploadSearch.isPending;
  const error = reviewing ? check.error : uploadSearch.error;
  let retry: (() => void) | undefined;
  if (reviewing) {
    retry = () => void check.refetch();
  } else if (upload) {
    retry = () => uploadSearch.mutate(upload.file);
  }

  return (
    <div className="space-y-16">
      <div
        ref={top}
        className="grid scroll-mt-24 gap-6 lg:grid-cols-12 lg:items-start"
      >
        <div className="lg:col-span-5">
          <PhotoDrop onFile={searchFile} caption={subject?.caption}>
            {subject ? (
              <QueryPhoto
                key={subject.src}
                src={subject.src}
                alt={subject.alt}
                marks={pending || !answer ? [] : toyMarks(answer)}
                scanning={pending}
              />
            ) : null}
          </PhotoDrop>
        </div>
        <div className="space-y-4 lg:col-span-7">
          <AnswerPanel
            answer={answer}
            pending={pending}
            error={error}
            onRetry={retry}
            idle={
              <ExamplePhotos photos={photos.data} onSelect={searchReview} />
            }
          />
          {reviewing && check.data && !pending ? (
            <TruthCheck checked={check.data} />
          ) : null}
        </div>
      </div>
      <ReviewPhotoPicker
        photos={photos.data}
        selectedId={photoId}
        onSelect={searchReview}
      />
    </div>
  );
}
