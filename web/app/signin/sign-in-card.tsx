"use client";
// The sign-in card: one Google button. Google always shows its account chooser, so a refused account can switch.
import { Alert, Button, Card } from "@heroui/react";
import { signIn } from "next-auth/react";
import { useState } from "react";

function message(error: string): string {
  return error === "AccessDenied"
    ? "That Google account doesn't have access. Choose the shop's account."
    : "Sign-in didn't work. Try again.";
}

export function SignInCard({ error, from }: { error?: string; from?: string }) {
  const [pending, setPending] = useState(false);

  const start = () => {
    setPending(true);
    signIn("google", { redirectTo: from ?? "/" }, { prompt: "select_account" }).catch(() => setPending(false));
  };

  return (
    <Card className="w-full max-w-sm">
      <Card.Header>
        <Card.Title>Sign in</Card.Title>
        <Card.Description>Use the shop&apos;s Google account.</Card.Description>
      </Card.Header>
      <Card.Content className="flex flex-col gap-4">
        {error && (
          // on the subdued surface: an alert's own surface is the card's, so it would vanish into it
          <Alert status="danger" className="bg-surface-secondary">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description>{message(error)}</Alert.Description>
            </Alert.Content>
          </Alert>
        )}
        <Button fullWidth isPending={pending} onPress={start}>
          Sign in with Google
        </Button>
      </Card.Content>
    </Card>
  );
}
