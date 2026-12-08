import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function NotFoundPage() {
  return (
    <Card className="mx-auto max-w-lg">
      <CardHeader>
        <CardTitle>Page Not Found</CardTitle>
        <CardDescription>
          The requested Business World Engine route does not exist.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Link to="/">
          <Button>Return to Dashboard</Button>
        </Link>
      </CardContent>
    </Card>
  );
}
