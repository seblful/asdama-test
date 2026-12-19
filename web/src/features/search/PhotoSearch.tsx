import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { Outcome, ReviewPhoto } from "../../api/client";
import { AnswerGallery } from "../testset/AnswerGallery";
import { checkQuery, reviewPhotosQuery } from "../testset/queries";
import { Comparison, type Subject } from "./Comparison";
import { ExamplePhotos } from "./ExamplePhotos";
import { uploadSearchMutation } from "./queries";
import { TruthCheck } from "./TruthCheck";
import { usePastedImage } from "./usePastedImage";

interface Upload {
  file: File;
  url: string;
}

/**
 * Search for a toy by photo: one the user brings, or a buyer's photo from the
 * held-out reviews, whose answer is then checked against the card the buyer got.
 * Below stand a few of those photos as examples of each answer, then every one
 * of them with how its answer was judged; both stay after a search.
 *
 * The chosen review photo lives in the URL, so an answer can be linked to.
 */
export function PhotoSearch({
  photoId,
  answers,
  onPhotoChange,
}: {
  photoId?: string;
  /** The outcome the gallery of every answer opens on. */
  answers?: Outcome;
  onPhotoChange: (photoId: string | undefined) => void;
}) {
  const [upload, setUpload] = useState<Upload | null>(null);
  const uploadSearch = useMutation(uploadSearchMutation);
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
  let subject: Subject | undefined;
  if (review) {
    subject = {
      src: review.image_url,
      alt: "Фото покупателя из отзыва",
      label: "Фото покупателя",
    };
  } else if (!reviewing && upload) {
    subject = {
      src: upload.url,
      alt: "Ваше фото",
      label: "Ваше фото",
      caption: upload.file.name,
    };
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
    <div ref={top} className="scroll-mt-24 space-y-8">
      <Comparison
        key={subject?.src ?? "idle"}
        subject={subject}
        answer={answer}
        pending={pending}
        error={error}
        onRetry={retry}
        onFile={searchFile}
      />
      {reviewing && check.data && !pending ? (
        <TruthCheck checked={check.data} />
      ) : null}
      <ExamplePhotos
        photos={photos.data}
        selectedId={photoId}
        onSelect={searchReview}
      />
      {photos.data ? (
        <AnswerGallery
          photos={photos.data}
          outcome={answers}
          selectedId={photoId}
          onSelect={searchReview}
        />
      ) : null}
    </div>
  );
}
