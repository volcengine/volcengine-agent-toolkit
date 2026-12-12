package main

import (
	"encoding/json"
	"flag"
	"os"

	"github.com/volcengine/volcengine-go-sdk/volcengine/credentials/clicreds"
)

func main() {
	profile := flag.String("profile", "", "Authorized CLI profile")
	flag.Parse()
	if *profile == "" {
		os.Stderr.WriteString("An explicit CLI profile is required.\n")
		os.Exit(1)
	}
	// The official SDK owns cache loading, expiry checks and atomic refresh.
	result, err := clicreds.RefreshCliCredentials("", *profile)
	if err != nil || result == nil {
		os.Stderr.WriteString("Official SDK identity refresh failed; restore the selected CLI login.\n")
		os.Exit(1)
	}
	if result.PersistErr != nil {
		os.Stderr.WriteString("Official SDK could not persist the refreshed CLI identity.\n")
		os.Exit(1)
	}
	// Never serialize result.Value or SDK errors: both can contain credentials.
	json.NewEncoder(os.Stdout).Encode(map[string]interface{}{
		"status": "ready", "profile": *profile,
		"refreshed": result.Refreshed, "persisted": result.Persisted,
	})
}
