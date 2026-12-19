{
  "nodes": [
    {
      "parameters": {},
      "id": "3ccd233b-76a1-486c-a9fd-a13acb208b44",
      "name": "Manual Trigger",
      "type": "n8n-nodes-base.manualTrigger",
      "typeVersion": 1,
      "position": [
        -1056,
        1136
      ]
    },
    {
      "parameters": {
        "documentId": {
          "__rl": true,
          "value": "1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo",
          "mode": "list",
          "cachedResultName": "Shopify Products Automation",
          "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo/edit?usp=drivesdk"
        },
        "sheetName": {
          "__rl": true,
          "value": "gid=0",
          "mode": "list",
          "cachedResultName": "Sheet1",
          "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo/edit#gid=0"
        },
        "options": {}
      },
      "id": "f2e3fb86-2723-425d-b5b5-efc0003e1d00",
      "name": "Google Sheets: Read Rows",
      "type": "n8n-nodes-base.googleSheets",
      "typeVersion": 4,
      "position": [
        -720,
        1104
      ],
      "credentials": {
        "googleSheetsOAuth2Api": {
          "id": "Z1XivMH56Gt3SW1F",
          "name": "wallpapers.murals@gmail.com"
        }
      }
    },
    {
      "parameters": {
        "conditions": {
          "options": {
            "caseSensitive": true,
            "leftValue": "",
            "typeValidation": "strict",
            "version": 1
          },
          "conditions": [
            {
              "id": "7f96bea2-678b-4a83-a871-c49b58b36a29",
              "leftValue": "={{ $json['Is Ready?'] }}",
              "rightValue": "Yes",
              "operator": {
                "type": "string",
                "operation": "equals",
                "name": "filter.operator.equals"
              }
            }
          ],
          "combinator": "and"
        },
        "options": {}
      },
      "id": "a64494d9-9ff8-401e-bb1f-398c889115b0",
      "name": "IF: Is Ready?",
      "type": "n8n-nodes-base.if",
      "typeVersion": 2,
      "position": [
        -272,
        1104
      ]
    },
    {
      "parameters": {
        "conditions": {
          "options": {
            "caseSensitive": true,
            "leftValue": "",
            "typeValidation": "strict",
            "version": 1
          },
          "conditions": [
            {
              "id": "1a3c216e-c880-4b98-a7d6-12f7090663b7",
              "leftValue": "={{ $json.Type }}",
              "rightValue": "Mural",
              "operator": {
                "type": "string",
                "operation": "equals",
                "name": "filter.operator.equals"
              }
            }
          ],
          "combinator": "and"
        },
        "options": {}
      },
      "id": "0fae3e3c-0155-4d05-9b11-01330f607dd9",
      "name": "IF: Type == Mural",
      "type": "n8n-nodes-base.if",
      "typeVersion": 2,
      "position": [
        -48,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "// Merge Pattern (input 1) + Mural (input 2) into one consistently ordered stream\n// This avoids referencing node names and works even if one side is empty.\n\nconst s = v => (v ?? '').toString().trim();\n\n// input 0 = first inbound connection (Pattern)\n// input 1 = second inbound connection (Mural)\nconst pattern = $input.all(0).map(i => i.json);\nconst mural   = $input.all(1).map(i => i.json);\n\nlet all = [...pattern, ...mural];\n\n// Sort by SKU, fallback to handle, to keep stable order\nall.sort((a, b) => {\n  const ka = s(a.sku) || s(a.handle);\n  const kb = s(b.sku) || s(b.handle);\n  return ka.localeCompare(kb);\n});\n\nreturn all.map(obj => ({ json: obj }));"
      },
      "id": "c8cf0534-ff10-4816-b7d0-86d46b42b706",
      "name": "Code: Merge Builders → Single Stream",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        448,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "// De-dupe by handle so productSet runs once per product\nconst seen = new Set();\nconst out = [];\nfor (const { json } of items) {\n  const key = (json.handle || '').toLowerCase();\n  if (!key) continue;\n  if (seen.has(key)) continue;\n  seen.add(key);\n  out.push({ json });\n}\nreturn out;"
      },
      "id": "c197b787-1175-46bd-9b77-928b2a136823",
      "name": "Code: De‑dupe by handle",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        624,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* Diagnose with mapper‑consistent normalisation */\nconst tidy = s => String(s ?? '').replace(/\\s+/g,' ').trim();\nconst norm  = s => tidy(s).toLowerCase();\nconst tokens = s => tidy(s).split(',').map(tidy).filter(Boolean);\nconst labelOf = n => (n.fields||[]).find(f=>f.key==='label')?.value || '';\nconst SYN = {\n  'gray':'grey','multicolour':'multicolor','multi-colour':'multicolor','multi colour':'multicolor',\n  'peel and stick':'peel & stick','stick and peel':'peel & stick','prepasted':'pre-pasted','pre pasted':'pre-pasted'\n};\nconst canon = s => SYN[s] || s;\n\n// Incoming data from previous fetch\nconst data = $json.data || {};\n\n// Build sets of AVAILABLE labels (normalised+canon) per type\nconst availColors = new Set((data.colors?.nodes||[]).map(n => canon(norm(labelOf(n)))).filter(Boolean));\nconst availThemes = new Set((data.themes?.nodes||[]).map(n => canon(norm(labelOf(n)))).filter(Boolean));\nconst availApps   = new Set((data.apps  ?.nodes||[]).map(n => canon(norm(labelOf(n)))).filter(Boolean));\n\n// Read ALL runs from the merge (both products)\nconst merged = $items('Code: Merge Builders → Single Stream').map(i=>i.json);\n\nconst perProduct = merged.map(p => {\n  const needColorsOrig = tokens(p.sheet?.colour||'');\n  const needThemesOrig = tokens(p.sheet?.theme ||'');\n  const needAppsOrig   = tokens(p.sheet?.applicationMethods||'');\n\n  const needColors = needColorsOrig.map(x => canon(norm(x)));\n  const needThemes = needThemesOrig.map(x => canon(norm(x)));\n  const needApps   = needAppsOrig  .map(x => canon(norm(x)));\n\n  const missingColors = needColors.filter(x => !availColors.has(x));\n  const missingThemes = needThemes.filter(x => !availThemes.has(x));\n  const missingApps   = needApps  .filter(x => !availApps  .has(x));\n\n  return {\n    handle: p.handle,\n    sku: p.sku,\n    need: {\n      colors: needColorsOrig,\n      themes: needThemesOrig,\n      apps:   needAppsOrig,\n    },\n    missing: {\n      colors: missingColors,\n      themes: missingThemes,\n      apps:   missingApps,\n    }\n  };\n});\n\nreturn [{ json: {\n  available: {\n    colors: Array.from(availColors).sort(),\n    themes: Array.from(availThemes).sort(),\n    apps:   Array.from(availApps).sort(),\n  },\n  perProduct\n}}];"
      },
      "id": "9e5f497d-ec17-4503-ac20-aea57e557686",
      "name": "Code: Diagnose attribute coverage",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        1744,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* Build one inventoryItemUpdate batch per product (track = true) */\nconst products = $items('HTTP: Shopify productSet').map(i => i.json?.data?.productSet?.product).filter(Boolean);\nconst out = [];\nfor (const p of products) {\n  const edges = p?.variants?.edges || [];\n  const lines = [];\n  edges.forEach((e, i) => {\n    const id = e?.node?.inventoryItem?.id;\n    if (id) lines.push(`i${i}: inventoryItemUpdate(id: \\\"${id}\\\", input: { tracked: true }) { inventoryItem { id tracked } userErrors { field message } }`);\n  });\n  if (!lines.length) { out.push({ json: { query: 'query{shop{id}}' } }); continue; }\n  out.push({ json: { query: `mutation inventoryTrackBatch{\\n${lines.join('\\n')}\\n}` } });\n}\nreturn out;"
      },
      "id": "adf070f7-3cd3-4d43-a54b-71fd2dc9a175",
      "name": "Code: Build inventory track=TRUE (per product)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        2864,
        1104
      ]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": {
          "query": "query { locations(first: 50) { edges { node { id name } } } }"
        },
        "options": {}
      },
      "id": "2236ab5e-cd88-4d7f-8f7e-d128135083aa",
      "name": "HTTP: Locations (resolve)1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        3312,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "jsCode": "/* Build inventorySetOnHandQuantities per product using resolved location */\nconst TARGET_LOCATION_NAME = 'shop location'; // case-insensitive match; fallback to first\n\nconst products = $items('HTTP: Shopify productSet').map(i => i.json?.data?.productSet?.product).filter(Boolean);\nconst locEdges = $items('HTTP: Locations (resolve)1')[0]?.json?.data?.locations?.edges || [];\nlet target = locEdges.find(le => (le?.node?.name || '').toLowerCase() === TARGET_LOCATION_NAME.toLowerCase());\nif (!target && locEdges.length) target = locEdges[0];\nconst locationId = target?.node?.id;\n\nconst out = [];\nfor (const p of products) {\n  const edges = p?.variants?.edges || [];\n  const setQuantities = edges.map(e => ({\n    inventoryItemId: e?.node?.inventoryItem?.id,\n    locationId,\n    quantity: 999\n  })).filter(x => x.inventoryItemId && x.locationId);\n\n  if (!setQuantities.length) { out.push({ json: { query: 'query{shop{id}}', variables: {} } }); continue; }\n\n  out.push({ json: {\n    query: \"mutation inventorySetOnHand($input: InventorySetOnHandQuantitiesInput!) { inventorySetOnHandQuantities(input: $input) { inventoryAdjustmentGroup { reason } userErrors { field message } } }\",\n    variables: { input: { reason: 'restock', setQuantities } }\n  }});\n}\nreturn out;"
      },
      "id": "f435ef69-3ea7-4318-ae44-e88d59399eda",
      "name": "Code: Build inventory set 999 (per product)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        3536,
        1104
      ]
    },
    {
      "parameters": {
        "resource": "fileFolder",
        "searchMethod": "query",
        "queryString": "='{{ $json.id }}' in parents and trashed = false and mimeType contains 'image/'",
        "filter": {},
        "options": {}
      },
      "id": "1b227c65-22e3-4517-85ef-666fb1a2d108",
      "name": "Google Drive: List Images in Folder1",
      "type": "n8n-nodes-base.googleDrive",
      "typeVersion": 3,
      "position": [
        4432,
        1104
      ],
      "credentials": {
        "googleDriveOAuth2Api": {
          "id": "i33tb3x5PazshcYB",
          "name": "Google Drive account"
        }
      }
    },
    {
      "parameters": {
        "operation": "download",
        "fileId": {
          "__rl": true,
          "value": "={{ $json.id }}",
          "mode": "id"
        },
        "options": {}
      },
      "id": "7533ad79-548e-4acb-b6e6-1fece43a97e6",
      "name": "Google Drive: Download Image",
      "type": "n8n-nodes-base.googleDrive",
      "typeVersion": 3,
      "position": [
        4880,
        1104
      ],
      "credentials": {
        "googleDriveOAuth2Api": {
          "id": "i33tb3x5PazshcYB",
          "name": "Google Drive account"
        }
      }
    },
    {
      "parameters": {
        "content": "## Product creation and metafields",
        "height": 80,
        "width": 3520
      },
      "type": "n8n-nodes-base.stickyNote",
      "position": [
        -736,
        1376
      ],
      "typeVersion": 1,
      "id": "52a991ee-0352-4626-958c-f1a695179b05",
      "name": "Sticky Note4"
    },
    {
      "parameters": {
        "content": "## Inventory ",
        "height": 80,
        "width": 1088
      },
      "type": "n8n-nodes-base.stickyNote",
      "position": [
        2816,
        1376
      ],
      "typeVersion": 1,
      "id": "025a745c-a5fb-4da6-9f8c-644b8366b7fb",
      "name": "Sticky Note6"
    },
    {
      "parameters": {
        "content": "## Images & Alt Tags from GDrive to Shopify",
        "height": 80,
        "width": 2864
      },
      "type": "n8n-nodes-base.stickyNote",
      "position": [
        3952,
        1376
      ],
      "typeVersion": 1,
      "id": "2f82651a-4b20-4919-a261-5bde71632a48",
      "name": "Sticky Note7"
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ { query: $json.query, variables: $json.variables } }}",
        "options": {
          "timeout": 60000
        }
      },
      "id": "698000f3-68b8-43e5-b947-2495f80cb475",
      "name": "Shopify: productCreateMedia (GraphQL)1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        6672,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://api.openai.com/v1/chat/completions",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "openAiApi",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ ({\n  model: \"gpt-5-nano-2025-08-07\",\n  reasoning_effort: \"minimal\",\n  max_completion_tokens: 60,\n  response_format: { type: \"text\" },\n  messages: $json.request.messages\n}) }}",
        "options": {
          "timeout": 60000
        }
      },
      "id": "8af7486d-9c72-4ac3-a623-617f7a90ae94",
      "name": "HTTP: OpenAI Vision Alt (per image)1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        6000,
        1104
      ],
      "credentials": {
        "openAiApi": {
          "id": "v6B3bOtPm6TDrqbr",
          "name": "For UGC Project"
        }
      }
    },
    {
      "parameters": {
        "jsCode": "/* Build productUpdate to set status ACTIVE (one item per product) */\nconst products = $items('HTTP: Shopify productSet').map(i => i.json?.data?.productSet?.product).filter(Boolean);\nif (!products.length) return [{ json: { query: 'query { shop { id } }', variables: {} } }];\n\nconst query = 'mutation SetActive($input: ProductInput!) {\\n  productUpdate(input: $input) {\\n    product { id status }\\n    userErrors { field message }\\n  }\\n}';\n\nreturn products.map(p => ({ json: { query, variables: { input: { id: p.id, status: 'ACTIVE' } } } }));"
      },
      "id": "fe01be3b-3316-48d7-881d-189eb9713964",
      "name": "Code: Build productUpdate ACTIVE (per product)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        7120,
        1104
      ]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {}
      },
      "id": "2d67a8f4-e61e-490e-a446-ab6d28c49345",
      "name": "HTTP: Product status ACTIVE1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        7344,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {}
      },
      "id": "e7b9c087-9c74-46c9-8f41-0e5a80905088",
      "name": "HTTP: Publish to Channels1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        8240,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "content": "## Publication to channels and updating the status",
        "height": 80,
        "width": 1520
      },
      "type": "n8n-nodes-base.stickyNote",
      "position": [
        6848,
        1376
      ],
      "typeVersion": 1,
      "id": "a6b42a43-5257-4ee9-b42d-9fd6dafbfb9d",
      "name": "Sticky Note8"
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": {
          "query": "query ListPublications { publications(first: 50) { edges { node { id name } } } }",
          "variables": {}
        },
        "options": {}
      },
      "id": "7908edb6-f9e2-4e55-9fe3-0f7943a703a2",
      "name": "HTTP: List Publications1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        6896,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "jsCode": "/* Build publishablePublish mutations per product × publication */\n\nfunction norm(s){ return String(s||'').toLowerCase().trim(); }\n\n// Publications fetched earlier\nconst pubEdges = ($items('HTTP: List Publications1', 0, $runIndex)[0]?.json?.data?.publications?.edges) || [];\nconst available = pubEdges.map(e => ({ name: e?.node?.name || '', id: e?.node?.id || '' }))\n                         .filter(p => p.id && p.name);\n\n// Exclude Point of Sale\nconst filtered = available.filter(p => norm(p.name) !== 'point of sale');\n\n// Products built earlier\nconst products = $items('HTTP: Shopify productSet').map(i => i.json?.data?.productSet?.product).filter(Boolean);\n\nif (!products.length || !filtered.length) {\n  return [{ json: { query: 'query { shop { id } }', variables: {}, __warning: 'No products or publications resolved' } }];\n}\n\nconst query = `mutation publishProduct($id: ID!, $pubId: ID!) {\\n  publishablePublish(id: $id, input: { publicationId: $pubId }) {\\n    publishable { ... on Product { id title } }\\n    userErrors { field message }\\n  }\\n}`;\n\nconst out = [];\nfor (const p of products) {\n  for (const pub of filtered) {\n    out.push({ json: { query, variables: { id: p.id, pubId: pub.id } } });\n  }\n}\nreturn out;"
      },
      "id": "3853cd96-4847-49a9-b4a6-58d5fef6fe4b",
      "name": "Code: Build publishablePublish (per product)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        8016,
        1104
      ]
    },
    {
      "parameters": {
        "conditions": {
          "options": {
            "caseSensitive": true,
            "leftValue": "",
            "typeValidation": "strict",
            "version": 1
          },
          "conditions": [
            {
              "id": "d0a2c9b4-7e24-4a28-a3b0-2a4f9a9912a1",
              "leftValue": "={{ $json.Status }}",
              "rightValue": "Published",
              "operator": {
                "type": "string",
                "operation": "equals",
                "name": "filter.operator.equals"
              }
            }
          ],
          "combinator": "and"
        },
        "options": {}
      },
      "id": "61f7e2c0-8429-4ed0-b041-f8d2bc70dd79",
      "name": "IF: Status == Published — Skip1",
      "type": "n8n-nodes-base.if",
      "typeVersion": 2,
      "position": [
        -496,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* One item per product for sheet update. Pull sku from your per-product context */\nconst ctxItems = $items('Code: Prepare Media Context (per product)1') || [];\n// Deduplicate by SKU in case of multiple downstream branches\nconst seen = new Set();\nconst out = [];\nfor (const it of ctxItems) {\n  const sku = (it.json?.sku || '').trim();\n  if (!sku || seen.has(sku)) continue;\n  seen.add(sku);\n  out.push({ json: { SKU: sku, Status: 'Published' } });\n}\nreturn out;"
      },
      "id": "58e237f7-f8d3-4060-b31f-09b68e0aee28",
      "name": "Code: Build Sheet Update Payload1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        7568,
        1104
      ]
    },
    {
      "parameters": {
        "operation": "update",
        "documentId": {
          "__rl": true,
          "value": "1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo",
          "mode": "list",
          "cachedResultName": "Shopify Products Automation",
          "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo/edit?usp=drivesdk"
        },
        "sheetName": {
          "__rl": true,
          "value": "gid=0",
          "mode": "list",
          "cachedResultName": "Sheet1",
          "cachedResultUrl": "https://docs.google.com/spreadsheets/d/1tSob5sHjRcUclBC7eTijBDPFriFLikd9XrU6wm05PIo/edit#gid=0"
        },
        "columns": {
          "mappingMode": "autoMapInputData",
          "value": {},
          "matchingColumns": [
            "SKU"
          ],
          "schema": [
            {
              "id": "SKU",
              "displayName": "SKU",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true,
              "removed": false
            },
            {
              "id": "Type",
              "displayName": "Type",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Title",
              "displayName": "Title",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Description",
              "displayName": "Description",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Alt tags",
              "displayName": "Alt tags",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Shopify SEO Title",
              "displayName": "Shopify SEO Title",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Shopify SEO Description",
              "displayName": "Shopify SEO Description",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Is Ready?",
              "displayName": "Is Ready?",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Status",
              "displayName": "Status",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Shopify tags",
              "displayName": "Shopify tags",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Colour",
              "displayName": "Colour",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "shopify_pattern",
              "displayName": "shopify_pattern",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Theme",
              "displayName": "Theme",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "template_suffix",
              "displayName": "template_suffix",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "published_at",
              "displayName": "published_at",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "vendor",
              "displayName": "vendor",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "published_scope",
              "displayName": "published_scope",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "handle",
              "displayName": "handle",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Short Description",
              "displayName": "Short Description",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "Wallpaper application method",
              "displayName": "Wallpaper application method",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "imageBase64",
              "displayName": "imageBase64",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "imageMediaType",
              "displayName": "imageMediaType",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "sku",
              "displayName": "sku",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "type",
              "displayName": "type",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "suggested_keywords",
              "displayName": "suggested_keywords",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "draft_title",
              "displayName": "draft_title",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "draft_tags",
              "displayName": "draft_tags",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "draft_description",
              "displayName": "draft_description",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "existingTitles",
              "displayName": "existingTitles",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "string",
              "canBeUsedToMatch": true
            },
            {
              "id": "row_number",
              "displayName": "row_number",
              "required": false,
              "defaultMatch": false,
              "display": true,
              "type": "number",
              "canBeUsedToMatch": true,
              "readOnly": true,
              "removed": true
            }
          ],
          "attemptToConvertTypes": false,
          "convertFieldsToString": false
        },
        "options": {}
      },
      "id": "84f251f3-56af-403d-b8cb-3368d899e449",
      "name": "Google Sheets: Update Status → Published1",
      "type": "n8n-nodes-base.googleSheets",
      "typeVersion": 4,
      "position": [
        7792,
        1104
      ],
      "credentials": {
        "googleSheetsOAuth2Api": {
          "id": "Z1XivMH56Gt3SW1F",
          "name": "wallpapers.murals@gmail.com"
        }
      }
    },
    {
      "parameters": {
        "jsCode": "function extractLocation(xml){ if(!xml) return ''; const m=String(xml).match(/<Location>(.*?)<\\/Location>/i); return m?m[1]:''; }\n\n// Each input item is an HTTP upload response; keep its lineage\nreturn items.map((item, idx) => {\n  const xml = item.json?.data ?? item.json?.body ?? item.json;\n  const imageUrl = extractLocation(xml);\n  if (!imageUrl) throw new Error(`Staged upload Location URL not found at idx=${idx}`);\n\n  // Recover the correct product context from the JOIN node via paired index\n  const parentIdx = (item.pairedItem && item.pairedItem.item != null) ? item.pairedItem.item : idx;\n  const joinItem = $items('Code: Join Binary + Staged Target1', 0, $runIndex)[parentIdx] || {};\n  const product = joinItem.json?.product || {};\n  if (!product.productId) throw new Error(`Missing productId from Join at parentIdx=${parentIdx}`);\n\n  const ctx = { title: product.title, description: product.description, alt: product.alt } || {};\n\n  const baseText = [\n    'Context:',\n    `- Base keywords: ${String(ctx.alt||'').trim()}`,\n    `- Product title: ${String(ctx.title||'').trim()}`,\n    `- Product description: ${String((ctx.description||'').slice(0,800)).trim()}`,\n    '', 'Task:',\n    'Write ONE alt tag for the given product image.',\n    '— The alt text must be <=125 characters.',\n    '— Count characters programmatically before returning.',\n    '— If longer, shorten naturally while keeping meaning.',\n    '— Must be natural, human-readable, not keyword stuffing.',\n    '— Incorporate base keywords naturally.',\n    '— Clearly describe what is visible in the image (subject, style, colours, setting/room).',\n    '— Must be unique and distinct from other images of the same product.',\n    '— Return only the alt text as plain text, one line, no trailing punctuation, no hashtags or branding.'\n  ].join('\\n');\n\n  const messages = [\n    { role: 'system', content: 'You write a single accessible alt tag for product images. Output only the alt text, one line, no trailing punctuation.' },\n    { role: 'user', content: [ { type: 'text', text: baseText }, { type: 'image_url', image_url: { url: imageUrl } } ] }\n  ];\n\n  // Persist productId + imageUrl for downstream pairing\n  return { json: { request: { messages }, productId: product.productId, imageUrl }, pairedItem: { item: parentIdx } };\n});"
      },
      "id": "96c50064-d720-4de5-a985-c6c708cf8b55",
      "name": "Code: Extract Staged URL + Build Vision Prompt1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        5776,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "function cleanAlt(s){ let out = String(s||'').replace(/[\\r\\n]+/g,' ').trim(); if(out.length>125) out = out.slice(0,125).trim(); out = out.replace(/[\\s]+/g,' '); out = out.replace(/[\\.;:,!?]+$/,''); return out; }\n\nreturn items.map((item, idx) => {\n  const content = item.json?.choices?.[0]?.message?.content || '';\n  let alt = cleanAlt(content);\n\n  // Recover origin using paired lineage\n  const parentIdx = (item.pairedItem && item.pairedItem.item != null) ? item.pairedItem.item : idx;\n  const origin = $items('Code: Extract Staged URL + Build Vision Prompt1', 0, $runIndex)[parentIdx]?.json || {};\n\n  if(!alt){ alt = cleanAlt(origin?.title || origin?.imageUrl || 'Wallpaper image'); }\n  if(!origin.imageUrl) throw new Error(`Missing imageUrl origin at parentIdx=${parentIdx}`);\n  if(!origin.productId) throw new Error(`Missing productId origin at parentIdx=${parentIdx}`);\n\n  return { json: { productId: origin.productId, originalSource: origin.imageUrl, alt }, pairedItem: { item: parentIdx } };\n});"
      },
      "id": "e5390249-9169-4a32-8eaa-4d74467c9aaf",
      "name": "Code: Extract Alt From OpenAI1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        6224,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* Build productCreateMedia per product (group by productId) */\nconst query = 'mutation productCreateMedia($productId: ID!, $media: [CreateMediaInput!]!) {\\n  productCreateMedia(productId: $productId, media: $media) {\\n    media { id alt status }\\n    mediaUserErrors { field message code }\\n  }\\n}';\n\n// Group by productId\nconst buckets = new Map();\nfor (const it of items) {\n  const j = it.json || {};\n  const pid = j.productId;\n  if (!pid) continue;\n  const arr = buckets.get(pid) || [];\n  arr.push({ mediaContentType: 'IMAGE', originalSource: String(j.originalSource), alt: String(j.alt||'').slice(0,512) });\n  buckets.set(pid, arr);\n}\n\n// One mutation per product\nconst OUT = [];\nfor (const [productId, media] of buckets.entries()) {\n  if (!media.length) continue;\n  OUT.push({ json: { query, variables: { productId, media } } });\n}\n\nreturn OUT.length ? OUT : [{ json: { query: 'query{shop{id}}', variables: {} } }];"
      },
      "id": "c17a23fa-031f-45f5-aeea-ec3f42ce6c8f",
      "name": "Code: Build productCreateMedia (AI Alts)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        6448,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* JOIN DRIVER = Google Drive: Download Image1 (keeps lineage)\n   For each downloaded file (idx):\n   - grab matching staged target from stagedUploadsCreate1[idx]\n   - grab matching product context from Attach Product Context → Files[idx]\n   This avoids relying on HTTP node lineage (which is lost). */\n\nconst dlItems   = $items('Google Drive: Download Image', 0, $runIndex);\nconst stagedOut = $items('Shopify: stagedUploadsCreate', 0, $runIndex);\nconst attachOut = $items('Code: Attach Product Context → Files1', 0, $runIndex);\n\nif (!dlItems.length) throw new Error('Join: no download items.');\nif (stagedOut.length !== dlItems.length) {\n  throw new Error(`Join: count mismatch download=${dlItems.length} vs staged=${stagedOut.length}.`);\n}\nif (attachOut.length !== dlItems.length) {\n  throw new Error(`Join: count mismatch download=${dlItems.length} vs attach=${attachOut.length}.`);\n}\n\nfunction paramMap(staged){\n  const p = (staged?.json?.data?.stagedUploadsCreate?.stagedTargets || [])[0] || {};\n  return {\n    staged: p,\n    map: Object.fromEntries((p.parameters||[]).map(x => [String(x.name), String(x.value)]))\n  };\n}\n\nconst out = [];\nfor (let idx = 0; idx < dlItems.length; idx++) {\n  const dl     = dlItems[idx] || {};\n  const staged = stagedOut[idx] || {};\n  const attach = attachOut[idx] || {};\n\n  const product = attach.json?.product;\n  if (!product?.productId) throw new Error(`Join[idx=${idx}]: missing productId from Attach.`);\n  if (!dl.binary?.data)    throw new Error(`Join[idx=${idx}]: missing binary from Download.`);\n\n  const pm = paramMap(staged);\n  out.push({\n    json: { staged: pm.staged, stagedParamMap: pm.map, product },\n    binary: dl.binary,\n    // lock lineage to the originating product index going forward\n    pairedItem: { item: idx }\n  });\n}\n\nreturn out;"
      },
      "id": "be8e0667-7ee6-41b3-ad8d-15ffaac5709d",
      "name": "Code: Join Binary + Staged Target1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        5328,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "/* Robust file → product context matcher (works for murals & patterns)\n   Strategy:\n   1) Build maps from the per-product context (SKU + handle).\n   2) For each file, try to extract SKU from filename (e.g., \"10_EM299_...\", \"Sample_EM278_...\").\n   3) Match by SKU (primary), otherwise fall back to pairedItem lineage (index).\n   4) Preserve pairedItem for downstream nodes.\n*/\n\nfunction norm(s){ return String(s||'').toLowerCase().trim(); }\n\nfunction firstOf(...vals){ for (const v of vals) { if (v != null && String(v).trim() !== '') return v; } return ''; }\n\n// Extract SKU from common naming patterns: e.g. \"10_EM299_...\", \"EM300_...\", \"Sample_EM278_...\"\nfunction extractSkuFromName(name=''){\n  const n = String(name);\n  // common forms: <index>_EM299_, EM299_, Sample_EM278_, etc.\n  let m = n.match(/(?:^|[_\\-\\s])(EM\\d{2,}|[A-Z]{2,}\\d{2,})(?:[_\\-\\s\\.]|$)/i);\n  if (m) return m[1].toUpperCase();\n  return '';\n}\n\n// 1) Load contexts from \"Code: Prepare Media Context (per product)\"\nconst ctxItems = $items('Code: Prepare Media Context (per product)1', 0, $runIndex) || [];\nif (!ctxItems.length) {\n  throw new Error('No product context items found. Ensure \"Code: Prepare Media Context (per product)\" produced productId.');\n}\n\nconst ctxBySku = new Map();\nconst ctxByHandle = new Map();\nctxItems.forEach(it => {\n  const j = it.json || {};\n  const sku = norm(j.sku);\n  const handle = norm(j.handle);\n  if (sku) ctxBySku.set(sku, j);\n  if (handle) ctxByHandle.set(handle, j);\n});\n\nreturn items.map((item, idx) => {\n  const filename = firstOf(item.json?.name, item.binary?.data?.fileName, '');\n  const skuGuess = extractSkuFromName(filename);\n\n  // Prefer exact SKU match\n  let ctx = skuGuess ? ctxBySku.get(norm(skuGuess)) : undefined;\n\n  // Fallback: keep lineage via pairedItem or index (this covers cases with more files than contexts)\n  if (!ctx) {\n    const parentIdx = (item.pairedItem && item.pairedItem.item != null)\n      ? Math.min(item.pairedItem.item, ctxItems.length - 1)\n      : Math.min(idx, ctxItems.length - 1);\n    ctx = ctxItems[parentIdx]?.json;\n  }\n\n  if (!ctx || !ctx.productId) {\n    const debugBits = { idx, filename, skuGuess, knownSkus: Array.from(ctxBySku.keys()) };\n    throw new Error('Attach Context failed to resolve productId. Debug: ' + JSON.stringify(debugBits));\n  }\n\n  // Preserve lineage for downstream nodes\n  const parentIdxOut = (item.pairedItem && item.pairedItem.item != null)\n    ? item.pairedItem.item\n    : idx;\n\n  return {\n    json: { ...item.json, product: ctx },\n    binary: item.binary,\n    pairedItem: { item: parentIdxOut }\n  };\n});"
      },
      "id": "4c59a1a1-c59e-4933-8138-f242ba986cff",
      "name": "Code: Attach Product Context → Files1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        4656,
        1104
      ]
    },
    {
      "parameters": {
        "jsCode": "const slugify = (str = \"\") => str.toString().normalize(\"NFKD\").replace(/[^\\w\\s-]/g, \"\").trim().replace(/[\\s_-]+/g, \"-\").replace(/^-+|-+$/g, \"\").toLowerCase();\n\n// Canonical option values (must match Shopify exactly)\nconst MATERIALS = [\"Pre-pasted\", \"Peel & stick\", \"Vinyl\", \"Traditional\"];\n\n// Universal sample sizes\nconst S_SAMPLE_SM = 'Small sample 8\" W x 12\" H';\nconst S_SAMPLE_LG = 'Large sample 24\" W x 18\" H';\n\n// Full mural size list (samples first)\nconst SIZE_VALUES_MURAL = [\n  S_SAMPLE_SM,\n  S_SAMPLE_LG,\n  '23.5\" W x 60\" H',\n  '60\" W x 40\" H',\n  '90\" W x 60\" H',\n  '94.5\" W x 75.6\" H',\n  '96\" W x 72\" H',\n  '113\" W x 96\" H',\n  '120\" W x 80\" H',\n  '132\" W x 106\" H',\n  '150\" W x 100\" H',\n  '151\" W x 120\" H',\n  '170\" W x 161\" H',\n  '189\" W x 103\" H',\n  '189\" W x 130\" H',\n  '200\" W x 110\" H',\n  '291\" W x 130\" H'\n];\n\n// Price tables (USD) per material\nconst MURAL_PRICE = {\n  \"Peel & stick\": {\n    [S_SAMPLE_SM]: \"9.99\",\n    [S_SAMPLE_LG]: \"20.99\",\n    '23.5\" W x 60\" H': \"96\",\n    '60\" W x 40\" H': \"142\",\n    '90\" W x 60\" H': \"284\",\n    '94.5\" W x 75.6\" H': \"367\",\n    '96\" W x 72\" H': \"356\",\n    '113\" W x 96\" H': \"543\",\n    '120\" W x 80\" H': \"483\",\n    '132\" W x 106\" H': \"691\",\n    '150\" W x 100\" H': \"739\",\n    '151\" W x 120\" H': \"886\",\n    '170\" W x 161\" H': \"1324\",\n    '189\" W x 103\" H': \"950\",\n    '189\" W x 130\" H': \"1192\",\n    '200\" W x 110\" H': \"1070\",\n    '291\" W x 130\" H': \"1819\"\n  },\n  \"Pre-pasted\": {\n    [S_SAMPLE_SM]: \"9.99\",\n    [S_SAMPLE_LG]: \"20.99\",\n    '23.5\" W x 60\" H': \"95\",\n    '60\" W x 40\" H': \"141\",\n    '90\" W x 60\" H': \"280\",\n    '94.5\" W x 75.6\" H': \"361\",\n    '96\" W x 72\" H': \"351\",\n    '113\" W x 96\" H': \"534\",\n    '120\" W x 80\" H': \"476\",\n    '132\" W x 106\" H': \"680\",\n    '150\" W x 100\" H': \"727\",\n    '151\" W x 120\" H': \"872\",\n    '170\" W x 161\" H': \"1302\",\n    '189\" W x 103\" H': \"935\",\n    '189\" W x 130\" H': \"1172\",\n    '200\" W x 110\" H': \"1053\",\n    '291\" W x 130\" H': \"1789\"\n  },\n  \"Vinyl\": {\n    [S_SAMPLE_SM]: \"12.99\",\n    [S_SAMPLE_LG]: \"23.99\",\n    '23.5\" W x 60\" H': \"115\",\n    '60\" W x 40\" H': \"175\",\n    '90\" W x 60\" H': \"359\",\n    '94.5\" W x 75.6\" H': \"465\",\n    '96\" W x 72\" H': \"451\",\n    '113\" W x 96\" H': \"691\",\n    '120\" W x 80\" H': \"615\",\n    '132\" W x 106\" H': \"883\",\n    '150\" W x 100\" H': \"945\",\n    '151\" W x 120\" H': \"1136\",\n    '170\" W x 161\" H': \"1700\",\n    '189\" W x 103\" H': \"1218\",\n    '189\" W x 130\" H': \"1529\",\n    '200\" W x 110\" H': \"1373\",\n    '291\" W x 130\" H': \"2339\"\n  },\n  \"Traditional\": {\n    [S_SAMPLE_SM]: \"9.99\",\n    [S_SAMPLE_LG]: \"16.99\",\n    '23.5\" W x 60\" H': \"84\",\n    '60\" W x 40\" H': \"123\",\n    '90\" W x 60\" H': \"240\",\n    '94.5\" W x 75.6\" H': \"308\",\n    '96\" W x 72\" H': \"299\",\n    '113\" W x 96\" H': \"453\",\n    '120\" W x 80\" H': \"405\",\n    '132\" W x 106\" H': \"576\",\n    '150\" W x 100\" H': \"616\",\n    '151\" W x 120\" H': \"738\",\n    '170\" W x 161\" H': \"1100\",\n    '189\" W x 103\" H': \"791\",\n    '189\" W x 130\" H': \"990\",\n    '200\" W x 110\" H': \"890\",\n    '291\" W x 130\" H': \"1509\"\n  }\n};\n\nreturn items.map(({ json }) => {\n  const s = (k, d = \"\") => (json[k] ?? d);\n  const titleSheet = s(\"Title\");\n  const seoTitleSheet = s(\"Shopify SEO Title\");\n  const rawTitle = titleSheet || seoTitleSheet || s(\"Etsy title\") || s(\"draft_title\") || \"\";\n  const seoTitle = seoTitleSheet || titleSheet || rawTitle;\n\n  const rawHandle = s(\"Handle\");\n  const handle = rawHandle ? slugify(rawHandle) : slugify(rawTitle);\n  const tags = (s(\"Shopify tags\") || \"\").split(\",\").map(t => t.trim()).filter(Boolean);\n  const baseSKU = s(\"SKU\") || \"\";\n\n  const productCore = {\n    identifier: { handle },\n    product: {\n      title: rawTitle,\n      descriptionHtml: s(\"Description\"),\n      vendor: \"ImagineWallpaper\",\n      productType: s(\"Type\") || \"Mural\",\n      templateSuffix: \"new_product_page\",\n      status: \"DRAFT\",\n      tags,\n      seo: { title: seoTitle, description: s(\"Shopify SEO Description\") || \"\" },\n      options: [\n        { name: \"Wallpaper application method\", values: MATERIALS },\n        { name: \"Size\", values: SIZE_VALUES_MURAL }\n      ]\n    },\n    files: [],\n    variants: []\n  };\n\n  for (const material of MATERIALS) {\n    for (const size of SIZE_VALUES_MURAL) {\n      const price = MURAL_PRICE?.[material]?.[size];\n      if (!price) throw new Error(`Missing price in Mural matrix for ${material} ||| ${size}`);\n      productCore.variants.push({\n        title: `${material} / ${size}`,\n        sku: baseSKU,\n        options: [material, size],\n        price: String(price)\n      });\n    }\n  }\n\n  return { json: {\n    sku: baseSKU,\n    type: \"Mural\",\n    handle,\n    productCore,\n    sheet: {\n      alt: s(\"Alt tags\") || s(\"Alt\") || \"\",\n      colour: s(\"Colour\") || \"\",\n      theme: s(\"Theme\") || \"\",\n      applicationMethods: s(\"Wallpaper application method\") || \"\",\n      sustainability: s(\"Sustainability\") || \"\",\n      shortDescription: s(\"Short Description\") || s(\"Short description\") || s(\"short_description\") || s(\"Short Desc\") || s(\"Short desc\") || \"\"\n    }\n  } };\n});"
      },
      "id": "1bf2a30f-1ff3-443e-b44e-3e2d4183899c",
      "name": "Code: Build Mural JSON (matrix v4)",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        208,
        1008
      ]
    },
    {
      "parameters": {
        "jsCode": "const slugify = (str = \"\") => str.toString().normalize(\"NFKD\").replace(/[^\\w\\s-]/g, \"\").trim().replace(/[\\s_-]+/g, \"-\").replace(/^-+|-+$/g, \"\").toLowerCase();\n\nconst METHODS = [\"Pre-pasted\", \"Peel & stick\", \"Vinyl\", \"Traditional\"];\n\nconst S_SAMPLE_SM = 'Small sample 8\" W x 12\" H';\nconst S_SAMPLE_LG = 'Large sample 24\" W x 18\" H';\n\nconst SIZES_PATTERN = [\n  S_SAMPLE_SM,\n  S_SAMPLE_LG,\n  '28\" W x 36\" H',\n  '28\" W x 60\" H',\n  '28\" W x 72\" H',\n  '28\" W x 80\" H',\n  '28\" W x 84\" H',\n  '28\" W x 96\" H',\n  '28\" W x 100\" H',\n  '28\" W x 108\" H',\n  '28\" W x 112\" H',\n  '28\" W x 120\" H',\n  '28\" W x 132\" H',\n  '28\" W x 144\" H',\n  '28\" W x 158\" H',\n  '28\" W x 197\" H'\n];\n\nconst PRICES_PATTERN = {\n  'Peel & stick': {\n    [S_SAMPLE_SM]: '9.99',\n    [S_SAMPLE_LG]: '20.99',\n    '28\" W x 36\" H': '77', \n    '28\" W x 60\" H': '108', \n    '28\" W x 72\" H': '124', \n    '28\" W x 80\" H': '135',\n    '28\" W x 84\" H': '140', \n    '28\" W x 96\" H': '156', \n    '28\" W x 100\" H': '161', \n    '28\" W x 108\" H': '172',\n    '28\" W x 112\" H': '177', \n    '28\" W x 120\" H': '188', \n    '28\" W x 132\" H': '204', \n    '28\" W x 144\" H': '220',\n    '28\" W x 158\" H': '238', \n    '28\" W x 197\" H': '290'\n  },\n  'Pre-pasted': {\n    [S_SAMPLE_SM]: '9.99', \n    [S_SAMPLE_LG]: '20.99',\n    '28\" W x 36\" H': '76', \n    '28\" W x 60\" H': '107', \n    '28\" W x 72\" H': '123', \n    '28\" W x 80\" H': '133',\n    '28\" W x 84\" H': '138', \n    '28\" W x 96\" H': '154', \n    '28\" W x 100\" H': '159', \n    '28\" W x 108\" H': '170',\n    '28\" W x 112\" H': '175', \n    '28\" W x 120\" H': '185', \n    '28\" W x 132\" H': '201', \n    '28\" W x 144\" H': '217',\n    '28\" W x 158\" H': '235', \n    '28\" W x 197\" H': '286'\n  },\n  'Vinyl': {\n    // Samples are universal and required for patterns too\n    [S_SAMPLE_SM]: '12.99', \n    [S_SAMPLE_LG]: '23.99',\n    '28\" W x 36\" H': '90', \n    '28\" W x 60\" H': '132', \n    '28\" W x 72\" H': '152', \n    '28\" W x 80\" H': '166',\n    '28\" W x 84\" H': '173', \n    '28\" W x 96\" H': '193', \n    '28\" W x 100\" H': '200', \n    '28\" W x 108\" H': '214',\n    '28\" W x 112\" H': '220', \n    '28\" W x 120\" H': '234', \n    '28\" W x 132\" H': '255', \n    '28\" W x 144\" H': '275',\n    '28\" W x 158\" H': '299', \n    '28\" W x 197\" H': '366'\n  },\n    'Traditional': {\n    [S_SAMPLE_SM]: '9.99', \n    [S_SAMPLE_LG]: '16.99',\n    '28\" W x 36\" H': '68', \n    '28\" W x 60\" H': '95', \n    '28\" W x 72\" H': '108', \n    '28\" W x 80\" H': '117',\n    '28\" W x 84\" H': '121', \n    '28\" W x 96\" H': '134', \n    '28\" W x 100\" H': '138', \n    '28\" W x 108\" H': '147',\n    '28\" W x 112\" H': '152', \n    '28\" W x 120\" H': '160', \n    '28\" W x 132\" H': '174', \n    '28\" W x 144\" H': '187',\n    '28\" W x 158\" H': '202', \n    '28\" W x 197\" H': '245'\n  }\n};\n\nreturn items.map(({ json }) => {\n  const s = (k, d = \"\") => (json[k] ?? d);\n  const titleSheet = s('Title');\n  const seoTitleSheet = s('Shopify SEO Title');\n  const rawTitle = titleSheet || seoTitleSheet || s('Etsy title') || s('draft_title') || '';\n  const seoTitle = seoTitleSheet || titleSheet || rawTitle;\n\n  const rawHandle = s('Handle');\n  const handle = rawHandle ? slugify(rawHandle) : slugify(rawTitle);\n  const tags = (s('Shopify tags') || '').split(',').map(t => t.trim()).filter(Boolean);\n  const baseSKU = s('SKU') || '';\n\n  const productCore = {\n    identifier: { handle },\n    product: {\n      title: rawTitle,\n      descriptionHtml: s('Description'),\n      vendor: 'ImagineWallpaper',\n      productType: 'Pattern',\n      templateSuffix: 'new_product_page',\n      status: 'DRAFT',\n      tags,\n      seo: { title: seoTitle, description: s('Shopify SEO Description') || '' },\n      options: [\n        { name: 'Wallpaper application method', values: METHODS },\n        { name: 'Size', values: SIZES_PATTERN }\n      ]\n    },\n    files: [],\n    variants: []\n  };\n\n  for (const method of METHODS) {\n    const table = PRICES_PATTERN[method] || {};\n    for (const size of SIZES_PATTERN) {\n      const price = table[size];\n      if (!price) throw new Error(`Missing price for Pattern → ${method} × ${size}`);\n      productCore.variants.push({\n        title: `${method} / ${size}`,\n        sku: baseSKU,\n        options: [method, size],\n        price: String(price)\n      });\n    }\n  }\n\n  return { json: {\n    sku: baseSKU,\n    type: 'Pattern',\n    handle,\n    productCore,\n    sheet: {\n      alt: s('Alt tags') || s('Alt') || '',\n      colour: s('Colour') || '',\n      theme: s('Theme') || '',\n      applicationMethods: s('Wallpaper application method') || '',\n      sustainability: s('Sustainability') || '',\n      shortDescription: s('Short Description') || s('Short description') || s('short_description') || s('Short Desc') || s('Short desc') || ''\n    }\n  } };\n});"
      },
      "id": "8f0b3071-128c-4ce3-a35f-1dff65d8e73c",
      "name": "Code: Build Pattern JSON (matrix v2)",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        208,
        1216
      ]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ ({\n  query: `mutation productSet($input: ProductSetInput!, $identifier: ProductSetIdentifiers) {\n    productSet(input: $input, identifier: $identifier) {\n      product {\n        id\n        handle\n        status\n        variants(first: 100) {\n          edges {\n            node {\n              id\n              title\n              sku\n              price\n              selectedOptions { name value }\n              inventoryItem { id }\n            }\n          }\n        }\n      }\n      userErrors { field message }\n    }\n  }`,\n  variables: {\n    identifier: { handle: $json.handle },\n    input: {\n      title: $json.productCore.product.title,\n      descriptionHtml: $json.productCore.product.descriptionHtml,\n      vendor: $json.productCore.product.vendor || \"ImagineWallpaper\",\n      productType: $json.productCore.product.productType,\n      templateSuffix: \"new_product_page\",\n      status: \"DRAFT\",\n      tags: $json.productCore.product.tags,\n      seo: $json.productCore.product.seo,\n      handle: $json.handle,\n      productOptions: ($json.productCore.product.options || []).map(o => ({\n        name: o.name,\n        values: (o.values || []).map(v => ({ name: v }))\n      })),\n      variants: ($json.productCore.variants || []).map(v => ({\n        sku: v.sku,\n        price: String(v.price),\n        optionValues: [\n          { optionName: \"Wallpaper application method\", name: v.options[0] },\n          { optionName: \"Size\", name: v.options[1] }\n        ]\n      }))\n    }\n  }\n}) }}",
        "options": {}
      },
      "id": "e86cfdc6-174c-429a-923a-8457f8c2ba24",
      "name": "HTTP: Shopify productSet",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        848,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": {
          "query": "mutation setCategory($input: ProductInput!) { productUpdate(input: $input) { product { id } userErrors { field message } } }",
          "variables": {
            "input": {
              "id": "={{ $item($itemIndex).$node['HTTP: Shopify productSet'].json.data.productSet.product.id }}",
              "category": "gid://shopify/TaxonomyCategory/hg-3-68"
            }
          }
        },
        "options": {}
      },
      "id": "b22dadb2-5dba-47de-9d15-6b866dfeccda",
      "name": "HTTP: Set Category — Wallpaper (GraphQL)",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        1056,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": {
          "query": "query verifyCategory($id: ID!) { product(id: $id) { id title category { id fullName name } } }",
          "variables": {
            "id": "={{ $item($itemIndex).$node['HTTP: Shopify productSet'].json.data.productSet.product.id }}"
          }
        },
        "options": {}
      },
      "id": "6840b9c8-6266-49e7-866a-f49a4f10e6f8",
      "name": "HTTP: Verify Category",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        1296,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {}
      },
      "id": "c9c035c3-19f6-48e6-9a7a-fe1181ef1845",
      "name": "HTTP: Shopify metafieldsSet (Category Attributes)",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        2192,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "jsCode": "// Build metafieldsSet GraphQL per product using ALL runs + handle alignment (no index coupling)\n\n// helpers\nconst trim = v => String(v ?? '').trim();\nconst tidy = s => String(s ?? '').replace(/\\s+/g,' ').trim();\nconst norm = s => tidy(s).toLowerCase();\nconst tokens = s => trim(s).split(',').map(tidy).filter(Boolean);\nconst uniq = a => Array.from(new Set(a));\nconst labelOf = n => (n.fields || []).find(f => f.key === 'label')?.value || '';\nconst mapByLabelLower = (nodes = []) => Object.fromEntries(nodes.map(n => [norm(labelOf(n)), n.id]));\nconst SYN = {\n  'gray':'grey','multicolour':'multicolor','multi-colour':'multicolor','multi colour':'multicolor',\n  'peel and stick':'peel & stick','stick and peel':'peel & stick','prepasted':'pre-pasted','pre pasted':'pre-pasted'\n};\nconst canon = s => SYN[s] || s;\nconst toIds = (list, dict) => uniq(tokens(list).map(x => canon(norm(x))).map(k => dict[k]).filter(Boolean));\n\n// 1) Source arrays — read ALL runs\nconst mergedItems = $items('Code: Merge Builders → Single Stream').map(i => i.json);\nconst productSetOut = $items('HTTP: Shopify productSet').map(i => i.json?.data?.productSet?.product || {});\n\n// 2) Map handle -> product ID (case-insensitive)\nconst idByHandle = {};\nfor (const p of productSetOut) {\n  if (p && p.handle && p.id) idByHandle[norm(p.handle)] = p.id;\n}\n\n// 3) Fetched metaobject maps (this node receives the fetch output as input)\nconst data = ($json?.data) || ($node['HTTP: Fetch Metaobject Maps + Definitions (v2)']?.json?.data) || {};\nconst colorMap = mapByLabelLower(data.colors?.nodes || []);\nconst themeMap = mapByLabelLower(data.themes?.nodes || []);\nconst appMap   = mapByLabelLower(data.apps  ?.nodes || []);\n// Try to resolve Sustainability metaobjects if present (type likely \"shopify--sustainability\")\nconst sustainMap = mapByLabelLower(\n  (data.sustainability?.nodes || data.sustainabilities?.nodes || data.sustains?.nodes || [])\n);\n\n// 4) Build one GraphQL mutation per product (aligned by handle)\nconst OUT = [];\nfor (const item of mergedItems) {\n  const sheet = item?.sheet || {};\n  const ownerId = idByHandle[norm(item?.handle || '')];\n\n  const colourIds = toIds(sheet.colour || '', colorMap);\n  const themeIds  = toIds(sheet.theme  || '', themeMap);\n  const appIds    = toIds(sheet.applicationMethods || '', appMap);\n\n  // Sustainability: default to \"Responsibly sourced\" if sheet empty AND map has it\n  let sustainabilityInput = String(sheet.sustainability || '').trim();\n  if (!sustainabilityInput && sustainMap['responsibly sourced']) sustainabilityInput = 'Responsibly sourced';\n  const sustainIds = toIds(sustainabilityInput, sustainMap);\n\n  const metafields = [];\n  if (ownerId) {\n    if (colourIds.length) metafields.push({ ownerId, namespace:'shopify', key:'color-pattern',                type:'list.metaobject_reference', value: JSON.stringify(colourIds) });\n    if (themeIds.length)  metafields.push({ ownerId, namespace:'shopify', key:'theme',                        type:'list.metaobject_reference', value: JSON.stringify(themeIds)  });\n    if (appIds.length)    metafields.push({ ownerId, namespace:'shopify', key:'wallpaper-application-method', type:'list.metaobject_reference', value: JSON.stringify(appIds)    });\n    if (sustainIds.length)metafields.push({ ownerId, namespace:'shopify', key:'sustainability',               type:'list.metaobject_reference', value: JSON.stringify(sustainIds) });\n  }\n\n  let payload;\n  if (metafields.length) {\n    payload = {\n      query: `mutation SetCatFields($metafields:[MetafieldsSetInput!]!){\\n  metafieldsSet(metafields:$metafields){\\n    metafields{ id namespace key type value }\\n    userErrors{ field message code }\\n  }\\n}`,\n      variables: { metafields }\n    };\n  } else {\n    payload = { query: 'query { shop { id } }', variables: {} };\n  }\n\n  OUT.push({ json: payload });\n}\n\nreturn OUT; "
      },
      "id": "939b5d7f-6623-4945-b7bd-236080eb9c58",
      "name": "Code: Map Attributes → metafieldsSet",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        1952,
        1104
      ]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": {
          "query": "query AttrRefsAndDefsV2 { colors: metaobjects(first: 250, type: \"shopify--color-pattern\") { nodes { id fields { key value } } } themes: metaobjects(first: 250, type: \"shopify--theme\") { nodes { id fields { key value } } } apps: metaobjects(first: 250, type: \"shopify--wallpaper-application-method\") { nodes { id fields { key value } } } sustainability: metaobjects(first: 250, type: \"shopify--sustainability\") { nodes { id fields { key value } } } defs: metafieldDefinitions(ownerType: PRODUCT, first: 200) { edges { node { id namespace key type { name } validations { name value } } } } }",
          "variables": {}
        },
        "options": {}
      },
      "id": "6067a8f7-6a41-41c8-a5c9-424bb8455449",
      "name": "HTTP: Fetch Metaobject Maps + Definitions (v2)",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        1520,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {
          "timeout": 60000
        }
      },
      "id": "94932303-8507-4b15-8dd8-a77f84c6df30",
      "name": "HTTP: metafieldsSet (Product Metafields)1",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        2656,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "jsCode": "/* Build metafieldsSet per product (My Funky Designs)\n   - custom.product_short_description (<=600 chars)\n   - descriptors.subtitle (<=150 chars, strip trailing \"- Peel & Stick\" / \"- Peel and Stick\")\n*/\nfunction tidy(v){ return String(v == null ? '' : v).replace(/\\r\\n?/g,'\\n').replace(/\\s+/g,' ').trim(); }\nfunction clamp(s,n){ s = String(s); return s.length>n ? s.slice(0,n) : s; }\nfunction normKey(s){ return String(s||'').toLowerCase().replace(/[\\s_-]+/g,' ').trim(); }\nfunction pick(obj, cs){ if(!obj) return ''; const m={}; for(const k of Object.keys(obj)) m[normKey(k)] = obj[k]; for(const c of cs){ const hit=m[normKey(c)]; if(hit!=null && String(hit).trim()!=='') return hit; } return ''; }\nfunction stripHtml(html){ return String(html||'').replace(/<[^>]*>/g,' ').replace(/\\s+/g,' ').trim(); }\nfunction firstParagraph(src){\n  if(!src) return '';\n  const raw = String(src).trim();\n  // If there's text before the first <p>, use it\n  const parts = raw.split(/<p/i);\n  if (parts[0] && parts[0].trim()) return parts[0].trim();\n  const m = raw.match(/<p[^>]*>([\\s\\S]*?)<\\/p>/i);\n  if (m) return m[1];\n  return raw;\n}\nfunction stripPeelAndStickSuffix(s){\n  // remove a trailing \"- Peel & Stick\" or \"- Peel and Stick\" (case-insensitive)\n  return String(s||'').replace(/(?:\\s*[\\-\\u2013\\u2014]\\s*)?(?:Peel\\s*&\\s*Stick|Peel\\s+and\\s+Stick)\\s*$/i,'').trim();\n}\n\n// Map handle -> productId from productSet\nconst idByHandle = {};\nfor (const it of ($items('HTTP: Shopify productSet')||[])){\n  const p = it.json?.data?.productSet?.product; if(p?.id && p?.handle){ idByHandle[normKey(p.handle)] = p.id; }\n}\n\nconst rows = ($items('Code: Merge Builders → Single Stream')||[]).map(i=>i.json||{});\nconst OUT=[]; const seen=new Set();\nfor (const r of rows){\n  const handle = tidy(r.handle||''); if(!handle) continue; const key = normKey(handle); if(seen.has(key)) continue; seen.add(key);\n  const ownerId = idByHandle[key]; if(!ownerId) continue;\n  const sheet = r.sheet||{};\n\n  // Subtitle from sheet title (fallbacks) and strip trailing \"Peel & Stick\" variant\n  const subtitleRaw = pick(sheet,['Title','Shopify SEO Title','Etsy title','draft_title']) || (r.productCore?.product?.title || '');\n  const subtitle = clamp(stripPeelAndStickSuffix(tidy(subtitleRaw)), 150);\n\n  // Short description = first paragraph of Description, max 600 chars\n  const descSrc = pick(sheet,['Description','description']) || (r.productCore?.product?.descriptionHtml || '');\n  let shortDesc = firstParagraph(descSrc);\n  shortDesc = clamp(tidy(stripHtml(shortDesc)), 600);\n\n  const metafields=[];\n  if(shortDesc) metafields.push({ ownerId, namespace:'custom',      key:'product_short_description', type:'multi_line_text_field',  value: shortDesc });\n  if(subtitle)  metafields.push({ ownerId, namespace:'descriptors', key:'subtitle',                  type:'single_line_text_field', value: subtitle });\n  if(!metafields.length) continue;\n\n  const query = 'mutation MetafieldsSet($metafields:[MetafieldsSetInput!]!){metafieldsSet(metafields:$metafields){metafields{ id namespace key type value }userErrors{ field message code }}}';\n  OUT.push({ json: { query, variables: { metafields } } });\n}\nreturn OUT.length?OUT:[{json:{query:'query{shop{id}}',variables:{}}}];"
      },
      "id": "07cac816-73e8-445e-8740-99e2ce8e8c82",
      "name": "Code: Build Product Metafields (Short Description + Subtitle)",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        2432,
        1104
      ]
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {
          "timeout": 60000
        }
      },
      "id": "7a128fa3-f144-4728-9a77-93c12ffa97b7",
      "name": "HTTP: Inventory track=TRUE (batch)",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        3088,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ $json }}",
        "options": {
          "timeout": 60000
        }
      },
      "id": "b9dc6885-6628-464a-98b8-0f72aba980f0",
      "name": "HTTP: Inventory quantity=999 (batch)",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4,
      "position": [
        3744,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      },
      "continueOnFail": true
    },
    {
      "parameters": {
        "jsCode": "/* Prepare per-product media context for image/alt pipeline\n   - description: FULL Description from the sheet (keep HTML)\n   - title: use as provided (no suffix stripping)\n   - alt: from sheet Alt / Alt tags (collapse whitespace)\n*/\nfunction asStr(v){ return v == null ? '' : String(v); }\nfunction collapse(s){ return String(s || '').replace(/\\s+/g, ' ').trim(); }\nfunction norm(s){ return collapse(s).toLowerCase(); }\n\n// Map handle -> productId from productSet\nconst idByHandle = {};\nfor (const it of ($items('HTTP: Shopify productSet') || [])) {\n  const p = it.json?.data?.productSet?.product;\n  if (p?.id && p?.handle) idByHandle[norm(p.handle)] = p.id;\n}\n\n// Source rows (built earlier)\nconst merged = ($items('Code: Merge Builders → Single Stream') || []).map(i => i.json);\n\nconst seen = new Set();\nconst out = [];\n\nfor (const m of merged) {\n  const handle = asStr(m?.handle);\n  const key = norm(handle);\n  if (!key || seen.has(key)) continue;\n  seen.add(key);\n\n  const productId = idByHandle[key] || '';\n  const sku = asStr(m?.sku).trim();\n  if (!productId || !sku) continue;\n\n  const sheet = m?.sheet || {};\n\n  // Title: use as provided (no stripping)\n  const title = asStr(m?.productCore?.product?.title || sheet['Title'] || '').trim();\n\n  // Description: FULL sheet description (keep HTML), fallback to productCore.descriptionHtml\n  const description = asStr(sheet['Description'] || sheet['description'] || m?.productCore?.product?.descriptionHtml || '');\n\n  // Alt text from sheet\n  const alt = collapse(sheet['Alt tags'] || sheet['Alt'] || sheet['alt'] || '');\n\n  out.push({ json: { productId, handle, sku, alt, title, description } });\n}\n\nreturn out;"
      },
      "id": "0242ae90-9def-40c5-9bce-d9a6d2317fc1",
      "name": "Code: Prepare Media Context (per product)1",
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [
        3984,
        1104
      ]
    },
    {
      "parameters": {
        "resource": "fileFolder",
        "searchMethod": "query",
        "queryString": "=mimeType = 'application/vnd.google-apps.folder'\nand name contains '{{ $json[\"sku\"] }}'\nand '1-Eg-pAeDnYZUA-3h2XH5S_ZewP1Y-3Tv' in parents\nand trashed = false\n",
        "returnAll": true,
        "filter": {
          "folderId": {
            "__rl": true,
            "value": "1-Eg-pAeDnYZUA-3h2XH5S_ZewP1Y-3Tv",
            "mode": "list",
            "cachedResultName": "Products_Lotus_Etsy",
            "cachedResultUrl": "https://drive.google.com/drive/folders/1-Eg-pAeDnYZUA-3h2XH5S_ZewP1Y-3Tv"
          }
        },
        "options": {}
      },
      "id": "d7b8e4d7-003d-47a4-85a3-11e80fc91944",
      "name": "Google Drive: Find SKU Folder (Published)1",
      "type": "n8n-nodes-base.googleDrive",
      "typeVersion": 3,
      "position": [
        4208,
        1104
      ],
      "credentials": {
        "googleDriveOAuth2Api": {
          "id": "i33tb3x5PazshcYB",
          "name": "Google Drive account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "https://ae2fac.myshopify.com/admin/api/2025-07/graphql.json",
        "authentication": "predefinedCredentialType",
        "nodeCredentialType": "shopifyOAuth2Api",
        "sendHeaders": true,
        "headerParameters": {
          "parameters": [
            {
              "name": "Content-Type",
              "value": "application/json"
            }
          ]
        },
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={\n  \"query\": \"mutation stagedUploadsCreate($input:[StagedUploadInput!]!){ stagedUploadsCreate(input:$input){ stagedTargets { url resourceUrl parameters { name value } } userErrors { field message } } }\",\n  \"variables\": {\n    \"input\": [\n      {\n        \"filename\": \"{{ $binary.data.fileName || ('image-' + $json.id + '.' + ($binary.data.fileExtension || 'jpg')) }}\",\n        \"mimeType\": \"{{ $binary.data.mimeType || ((($binary.data.fileExtension || '').toLowerCase() === 'png') ? 'image/png' : 'image/jpeg') }}\",\n        \"httpMethod\": \"POST\",\n        \"resource\": \"PRODUCT_IMAGE\"\n      }\n    ]\n  }\n}\n",
        "options": {
          "timeout": 60000
        }
      },
      "id": "9e88845d-dfff-44ff-b25f-6b0b68f6d86f",
      "name": "Shopify: stagedUploadsCreate",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4.2,
      "position": [
        5104,
        1104
      ],
      "credentials": {
        "shopifyOAuth2Api": {
          "id": "FBU1ljva4jyinctm",
          "name": "MyFunkyDesigns Shopify account"
        }
      }
    },
    {
      "parameters": {
        "method": "POST",
        "url": "={{ $json.staged.url }}",
        "sendBody": true,
        "contentType": "multipart-form-data",
        "bodyParameters": {
          "parameters": [
            {
              "name": "key",
              "value": "={{ $json.stagedParamMap['key'] }}"
            },
            {
              "name": "policy",
              "value": "={{ $json.stagedParamMap['policy'] }}"
            },
            {
              "name": "x-goog-credential",
              "value": "={{ $json.stagedParamMap['x-goog-credential'] }}"
            },
            {
              "name": "x-goog-algorithm",
              "value": "={{ $json.stagedParamMap['x-goog-algorithm'] }}"
            },
            {
              "name": "x-goog-date",
              "value": "={{ $json.stagedParamMap['x-goog-date'] }}"
            },
            {
              "name": "x-goog-signature",
              "value": "={{ $json.stagedParamMap['x-goog-signature'] }}"
            },
            {
              "name": "success_action_status",
              "value": "={{ $json.stagedParamMap['success_action_status'] }}"
            },
            {
              "name": "acl",
              "value": "={{ $json.stagedParamMap['acl'] }}"
            },
            {
              "name": "Content-Type",
              "value": "={{ $json.stagedParamMap['content-type'] || $json.stagedParamMap['Content-Type'] }}"
            },
            {
              "parameterType": "formBinaryData",
              "name": "file",
              "inputDataFieldName": "data"
            }
          ]
        },
        "options": {
          "timeout": 60000
        }
      },
      "id": "0a1284f4-7144-4231-84d3-b38843c303d4",
      "name": "Shopify: Upload to Staged URL",
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4.2,
      "position": [
        5552,
        1104
      ],
      "continueOnFail": true
    }
  ],
  "connections": {
    "Manual Trigger": {
      "main": [
        [
          {
            "node": "Google Sheets: Read Rows",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Google Sheets: Read Rows": {
      "main": [
        [
          {
            "node": "IF: Status == Published — Skip1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "IF: Is Ready?": {
      "main": [
        [
          {
            "node": "IF: Type == Mural",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "IF: Type == Mural": {
      "main": [
        [
          {
            "node": "Code: Build Mural JSON (matrix v4)",
            "type": "main",
            "index": 0
          }
        ],
        [
          {
            "node": "Code: Build Pattern JSON (matrix v2)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Merge Builders → Single Stream": {
      "main": [
        [
          {
            "node": "Code: De‑dupe by handle",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: De‑dupe by handle": {
      "main": [
        [
          {
            "node": "HTTP: Shopify productSet",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Diagnose attribute coverage": {
      "main": [
        [
          {
            "node": "Code: Map Attributes → metafieldsSet",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build inventory track=TRUE (per product)1": {
      "main": [
        [
          {
            "node": "HTTP: Inventory track=TRUE (batch)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Locations (resolve)1": {
      "main": [
        [
          {
            "node": "Code: Build inventory set 999 (per product)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build inventory set 999 (per product)1": {
      "main": [
        [
          {
            "node": "HTTP: Inventory quantity=999 (batch)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Google Drive: List Images in Folder1": {
      "main": [
        [
          {
            "node": "Code: Attach Product Context → Files1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Google Drive: Download Image": {
      "main": [
        [
          {
            "node": "Shopify: stagedUploadsCreate",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Shopify: productCreateMedia (GraphQL)1": {
      "main": [
        [
          {
            "node": "HTTP: List Publications1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: OpenAI Vision Alt (per image)1": {
      "main": [
        [
          {
            "node": "Code: Extract Alt From OpenAI1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build productUpdate ACTIVE (per product)1": {
      "main": [
        [
          {
            "node": "HTTP: Product status ACTIVE1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Product status ACTIVE1": {
      "main": [
        [
          {
            "node": "Code: Build Sheet Update Payload1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: List Publications1": {
      "main": [
        [
          {
            "node": "Code: Build productUpdate ACTIVE (per product)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build publishablePublish (per product)1": {
      "main": [
        [
          {
            "node": "HTTP: Publish to Channels1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "IF: Status == Published — Skip1": {
      "main": [
        [],
        [
          {
            "node": "IF: Is Ready?",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build Sheet Update Payload1": {
      "main": [
        [
          {
            "node": "Google Sheets: Update Status → Published1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Google Sheets: Update Status → Published1": {
      "main": [
        [
          {
            "node": "Code: Build publishablePublish (per product)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Extract Staged URL + Build Vision Prompt1": {
      "main": [
        [
          {
            "node": "HTTP: OpenAI Vision Alt (per image)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Extract Alt From OpenAI1": {
      "main": [
        [
          {
            "node": "Code: Build productCreateMedia (AI Alts)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build productCreateMedia (AI Alts)1": {
      "main": [
        [
          {
            "node": "Shopify: productCreateMedia (GraphQL)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Join Binary + Staged Target1": {
      "main": [
        [
          {
            "node": "Shopify: Upload to Staged URL",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Attach Product Context → Files1": {
      "main": [
        [
          {
            "node": "Google Drive: Download Image",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build Mural JSON (matrix v4)": {
      "main": [
        [
          {
            "node": "Code: Merge Builders → Single Stream",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build Pattern JSON (matrix v2)": {
      "main": [
        [
          {
            "node": "Code: Merge Builders → Single Stream",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Shopify productSet": {
      "main": [
        [
          {
            "node": "HTTP: Set Category — Wallpaper (GraphQL)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Set Category — Wallpaper (GraphQL)": {
      "main": [
        [
          {
            "node": "HTTP: Verify Category",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Verify Category": {
      "main": [
        [
          {
            "node": "HTTP: Fetch Metaobject Maps + Definitions (v2)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Shopify metafieldsSet (Category Attributes)": {
      "main": [
        [
          {
            "node": "Code: Build Product Metafields (Short Description + Subtitle)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Map Attributes → metafieldsSet": {
      "main": [
        [
          {
            "node": "HTTP: Shopify metafieldsSet (Category Attributes)",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Fetch Metaobject Maps + Definitions (v2)": {
      "main": [
        [
          {
            "node": "Code: Diagnose attribute coverage",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: metafieldsSet (Product Metafields)1": {
      "main": [
        [
          {
            "node": "Code: Build inventory track=TRUE (per product)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Build Product Metafields (Short Description + Subtitle)": {
      "main": [
        [
          {
            "node": "HTTP: metafieldsSet (Product Metafields)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Inventory track=TRUE (batch)": {
      "main": [
        [
          {
            "node": "HTTP: Locations (resolve)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "HTTP: Inventory quantity=999 (batch)": {
      "main": [
        [
          {
            "node": "Code: Prepare Media Context (per product)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Code: Prepare Media Context (per product)1": {
      "main": [
        [
          {
            "node": "Google Drive: Find SKU Folder (Published)1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Google Drive: Find SKU Folder (Published)1": {
      "main": [
        [
          {
            "node": "Google Drive: List Images in Folder1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Shopify: stagedUploadsCreate": {
      "main": [
        [
          {
            "node": "Code: Join Binary + Staged Target1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    },
    "Shopify: Upload to Staged URL": {
      "main": [
        [
          {
            "node": "Code: Extract Staged URL + Build Vision Prompt1",
            "type": "main",
            "index": 0
          }
        ]
      ]
    }
  },
  "pinData": {},
  "meta": {
    "templateCredsSetupCompleted": true,
    "instanceId": "3e4900b7b2ba84bf1a4fa9a1059c80c428a57bf556d6bec28b1dee76dcb38648"
  }
}
