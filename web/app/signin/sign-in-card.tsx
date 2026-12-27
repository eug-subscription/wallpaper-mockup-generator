"use client";
// The sign-in card: one Google button. Google always shows its account chooser, so a refused account can switch. Someone
// signed in already, whose access has ended or whose workspace is paused, can use another account or sign out.
import { Alert, Button, Card } from "@heroui/react";
import { buttonVariants } from "@heroui/styles";
import { signIn, signOut } from "next-auth/react";
import { useState } from "react";

const WHY: Record<string, string> = {
  AccessDenied: "That Google account doesn't have access. Choose the one your shop uses here.",
  removed: "You no longer have access.",
  paused: "This workspace is paused.",
  unavailable: "The app isn't answering just now. Try again in a minute.",
};

export function SignInCard({ error, from, as }: { error?: string; from?: string; as?: string }) {
  const [pending, setPending] = useState<"in" | "out" | null>(null);

  const start = () => {
    setPending("in");
    signIn("google", { redirectTo: from ?? "/" }, { prompt: "select_account" }).catch(() => setPending(null));
  };
  const leave = () => {
    setPending("out");
    signOut({ redirectTo: "/signin" }).catch(() => setPending(null));
  };

  return (
    <Card className="w-full max-w-sm">
      <Card.Header>
        <Card.Title>Sign in</Card.Title>
        <Card.Description>{as ? `You're signed in as ${as}.` : "Use your shop's Google account."}</Card.Description>
      </Card.Header>
      <Card.Content className="flex flex-col gap-4">
        {error && (
          // on the subdued surface: an alert's own surface is the card's, so it would vanish into it
          <Alert status="danger" className="bg-surface-secondary">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{WHY[error] ?? "Sign-in didn't work. Try again."}</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
        {as ? (
          <div className="flex flex-col gap-2">
            {!error && (
              // a full load, so nothing of an earlier account stays
              <a href={from ?? "/"} className={buttonVariants({ fullWidth: true })}>
                Open the app
              </a>
            )}
            <Button
              fullWidth
              variant={error ? "primary" : "secondary"}
              isPending={pending === "in"}
              isDisabled={pending === "out"}
              onPress={start}
            >
              Use another account
            </Button>
            <Button
              fullWidth
              variant="tertiary"
              isPending={pending === "out"}
              isDisabled={pending === "in"}
              onPress={leave}
            >
              Sign out
            </Button>
          </div>
        ) : (
          <Button fullWidth isPending={pending !== null} onPress={start}>
            Sign in with Google
          </Button>
        )}
      </Card.Content>
    </Card>
  );
}
