# ReviewCommentResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **bool** |  | [optional] 
**result** | [**ReviewComment**](ReviewComment.md) |  | [optional] 

## Example

```python
from qase.api_client_v1.models.review_comment_response import ReviewCommentResponse

# TODO update the JSON string below
json = "{}"
# create an instance of ReviewCommentResponse from a JSON string
review_comment_response_instance = ReviewCommentResponse.from_json(json)
# print the JSON string representation of the object
print(ReviewCommentResponse.to_json())

# convert the object into a dict
review_comment_response_dict = review_comment_response_instance.to_dict()
# create an instance of ReviewCommentResponse from a dict
review_comment_response_from_dict = ReviewCommentResponse.from_dict(review_comment_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


