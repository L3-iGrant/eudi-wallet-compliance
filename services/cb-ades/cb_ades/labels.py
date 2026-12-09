"""The labels, keys and URIs of ETSI TS 119 152-1 and of the COSE header
parameters it profiles."""

# COSE header parameters (RFC 9052, RFC 9360, RFC 9597).
ALG = 1
CRIT = 2
CONTENT_TYPE = 3
KID = 4
CWT_CLAIMS = 15
X5CHAIN = 33
X5T = 34
X5U = 35
# The CWT claim (RFC 8392) inside the CWT claims header parameter.
IAT = 6

# Signed header parameters (table 1).
X5TS = 261
SR_CMS = 262
SIG_PL = 263
SR_ATS = 264
ADO_TST = 265
SIG_PID = 266
SIG_D = 267

# The unsigned header parameter and the labels of its elements (table 8).
U_HEADERS = 268
SIG_TST = 1
VAL_DATA = 2
ARC_TST = 3
REFS = 4
SIG_R_TST = 5
RFS_TST = 6
SIG_PST = 7
COUNTER_SIGNATURE = 11
COUNTER_SIGNATURE0 = 12

# The mechanisms of the sigD header parameter (clause 5.2.8.2).
OBJECT_ID_BY_URI = "http://uri.etsi.org/19152/ObjectIdByURI"
OBJECT_ID_BY_URI_HASH = "http://uri.etsi.org/19152/ObjectIdByURIHash"

# The encoding of a DER PKI object (ETSI EN 319 132-1 clause 5.1.3).
DER_ENCODING = "http://uri.etsi.org/01903/v1.2.2#DER"

# Commitment types (annex C).
PROOF_OF_ORIGIN = "http://uri.etsi.org/01903/v1.2.2#ProofOfOrigin"
PROOF_OF_RECEIPT = "http://uri.etsi.org/01903/v1.2.2#ProofOfReceipt"
PROOF_OF_DELIVERY = "http://uri.etsi.org/01903/v1.2.2#ProofOfDelivery"
PROOF_OF_SENDER = "http://uri.etsi.org/01903/v1.2.2#ProofOfSender"
PROOF_OF_APPROVAL = "http://uri.etsi.org/01903/v1.2.2#ProofOfApproval"
PROOF_OF_CREATION = "http://uri.etsi.org/01903/v1.2.2#ProofOfCreation"
